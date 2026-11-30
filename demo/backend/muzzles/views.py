"""JSON API for the live demo. The single-page app posts multipart forms with the CSRF header."""

import logging
import mimetypes

from django.conf import settings
from django.db.models import Count, Prefetch
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import samples, services
from .models import Attempt, Cow, MuzzlePhoto
from .runtime import EngineUnavailable, get_engine, loaded_from, threshold

log = logging.getLogger(__name__)


def _url(field) -> str | None:
    return field.url if field else None


def _error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"error": message}, status=status)


def _cow_thumbs(animal_ids) -> dict[str, str | None]:
    out = {}
    for mp in MuzzlePhoto.objects.filter(cow__animal_id__in=animal_ids).exclude(crop="").select_related("cow"):
        out.setdefault(mp.cow.animal_id, mp.crop.url)
    return out


def attempt_payload(a: Attempt) -> dict:
    thumbs = _cow_thumbs([c["animal_id"] for c in a.candidates]) if a.candidates else {}
    return {
        "id": a.pk,
        "kind": a.kind,
        "outcome": a.outcome,
        "outcome_label": a.get_outcome_display(),
        "muzzle_found": a.box is not None,
        "box": a.box,
        "image_size": a.image_size,
        "detector_conf": a.detector_conf,
        "photo_url": _url(a.photo),
        "crop_url": _url(a.crop),
        "animal_id": a.best_animal_id if a.outcome == Attempt.Outcome.MATCHED else None,
        "best_animal_id": a.best_animal_id or None,
        "similarity": a.similarity,
        "threshold": a.threshold,
        "candidates": [{**c, "crop_url": thumbs.get(c["animal_id"])} for c in a.candidates],
        "expected_animal_id": a.expected_animal_id or None,
        "correct": a.correct,
        "elapsed_ms": a.elapsed_ms,
        "created_at": a.created_at.isoformat(),
    }


def cow_payload(c: Cow, photos: list[MuzzlePhoto] | None = None) -> dict:
    photos = photos if photos is not None else list(c.photos.all())
    crop = next((p.crop.url for p in photos if p.crop), None)
    return {
        "animal_id": c.animal_id,
        "name": c.name,
        "source": c.source,
        "source_label": c.get_source_display(),
        "photos": len(photos),
        "crop_url": crop,
        "created_at": c.created_at.isoformat(),
    }


def _engine_or_503():
    try:
        return get_engine(), None
    except EngineUnavailable as e:
        log.error("%s", e)
        return None, _error("The model weights are not loaded yet. See the server log.", 503)


# ------------------------------------------------------------------ endpoints
@require_GET
def status(request):
    try:
        engine = get_engine()
    except EngineUnavailable:
        return JsonResponse({"ready": False, "cows": Cow.objects.count()})
    cfg = engine.cfg
    return JsonResponse(
        {
            "ready": True,
            "weights_dir": str(loaded_from()),
            "threshold": round(threshold(engine), 4),
            "threshold_mode": settings.MATCH_THRESHOLD,
            "threshold_rule": cfg["matching"]["threshold_rule"],
            "thresholds": {"strict": engine.threshold, "balanced": engine.threshold_balanced},
            "enroll_images": cfg["matching"]["enroll_images"],
            "embedder": cfg["embedder"]["model"],
            "test_metrics": cfg.get("test_metrics", {}),
            "cows": Cow.objects.count(),
            "cows_enrolled_live": Cow.objects.filter(source=Cow.Source.ENROLLED).count(),
            "samples": samples.root() is not None,
            "max_upload_mb": settings.MAX_UPLOAD_MB,
        }
    )


@require_POST
def detect(request):
    upload = request.FILES.get("photo")
    if upload is None:
        return _error("attach a photograph as 'photo'")
    _, err = _engine_or_503()
    if err:
        return err
    try:
        attempt, analysis = services.detect(upload)
    except services.BadPhoto as e:
        return _error(str(e))
    payload = attempt_payload(attempt)
    if analysis.processed is not None:
        # the raw crop is only shown here, to make the effect of CLAHE + unsharp mask visible
        payload["raw_crop_data"] = services.data_url(analysis.processed.raw_crop, max_side=600)
    return JsonResponse(payload)


@require_POST
def identify(request):
    upload = request.FILES.get("photo")
    if upload is None:
        return _error("attach a photograph as 'photo'")
    _, err = _engine_or_503()
    if err:
        return err
    try:
        attempt = services.identify(upload, request.POST.get("expected_animal_id", ""))
    except services.BadPhoto as e:
        return _error(str(e))
    return JsonResponse(attempt_payload(attempt))


@require_http_methods(["GET", "POST"])
def cows(request):
    if request.method == "GET":
        qs = Cow.objects.annotate(n=Count("photos")).prefetch_related(
            Prefetch("photos", queryset=MuzzlePhoto.objects.exclude(crop=""))
        )
        return JsonResponse({"cows": [cow_payload(c, list(c.photos.all())) | {"photos": c.n} for c in qs]})

    uploads = request.FILES.getlist("photos")
    if not uploads:
        return _error("attach at least one photograph as 'photos'")
    _, err = _engine_or_503()
    if err:
        return err
    try:
        out = services.enroll(request.POST.get("animal_id", ""), uploads, request.POST.get("name", ""))
    except services.BadPhoto as e:
        return _error(str(e))
    body = {
        "created": out["created"],
        "cow": cow_payload(out["cow"]) if out["cow"] else None,
        "results": [
            {
                "filename": r["filename"],
                "muzzle_found": r["muzzle_found"],
                "elapsed_ms": r["elapsed_ms"],
                "photo_url": _url(r["photo"].photo) if r["photo"] else None,
                "crop_url": _url(r["photo"].crop) if r["photo"] else None,
                "box": r["photo"].box if r["photo"] else None,
                "image_size": r["photo"].image_size if r["photo"] else None,
                "detector_conf": r["photo"].detector_conf if r["photo"] else None,
            }
            for r in out["results"]
        ],
        "lookalike": out["lookalike"],
    }
    if out["cow"] is None:
        return JsonResponse(body | {"error": "No muzzle was found in any of the photographs."}, status=422)
    return JsonResponse(body, status=201 if out["created"] else 200)


@require_http_methods(["DELETE"])
def cow_detail(request, animal_id):
    cow = Cow.objects.filter(animal_id=animal_id).first()
    if cow is None:
        raise Http404
    if cow.source != Cow.Source.ENROLLED:
        return _error("Cows from the Week 4 gallery can only be removed in the admin console.", 403)
    cow.delete()
    return HttpResponse(status=204)


@require_GET
def attempts(request):
    limit = min(int(request.GET.get("limit", 12)), 50)
    return JsonResponse({"attempts": [attempt_payload(a) for a in Attempt.objects.all()[:limit]]})


@require_GET
def sample_list(request):
    in_db = set(Cow.objects.values_list("animal_id", flat=True))
    return JsonResponse(
        {
            "enabled": samples.root() is not None,
            "animals": [
                {"animal_id": a, "in_database": a in in_db, "photos": photos}
                for a, photos in samples.animals().items()
            ],
        }
    )


@require_GET
@cache_control(max_age=3600, private=True)
def sample_file(request, animal_id, name):
    p = samples.path(animal_id, name)
    if p is None:
        raise Http404
    if request.GET.get("thumb"):
        return HttpResponse(samples.thumbnail(p, p.stat().st_mtime), content_type="image/jpeg")
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return FileResponse(open(p, "rb"), content_type=ctype)


@ensure_csrf_cookie
def spa(request, path=""):
    """The built React app. Every non-API path returns index.html so client-side routes reload."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.is_file():
        return HttpResponse(
            "The frontend is not built. Run `pnpm build` in demo/frontend, or use the Vite dev server on :5173.",
            content_type="text/plain",
            status=503,
        )
    return HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
