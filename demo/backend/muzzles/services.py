"""The demo's operations: detect, identify and enroll. Views stay thin; this is what the tests drive."""

from __future__ import annotations

import base64
import io
import time
import uuid
from dataclasses import dataclass

import cv2
import numpy as np
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, UnidentifiedImageError

from .engine import Processed, load_image
from .models import Attempt, Cow, MuzzlePhoto
from .runtime import get_engine, threshold

PREVIEW_LONG_SIDE = 1600


class BadPhoto(ValueError):
    pass


@dataclass
class Analysis:
    processed: Processed | None
    preview: ContentFile
    image_size: tuple[int, int]
    filename: str
    elapsed_ms: int


@dataclass
class Match:
    animal_id: str
    cow_pk: int
    similarity: float


# ------------------------------------------------------------------ images
def _jpeg(rgb: np.ndarray, quality: int = 88) -> ContentFile:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, "JPEG", quality=quality, optimize=True)  # no EXIF: GPS stays out
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def data_url(rgb: np.ndarray, max_side: int = 600) -> str:
    """Small inline JPEG, for images shown once and not worth storing."""
    h, w = rgb.shape[:2]
    s = min(1.0, max_side / max(h, w))
    if s < 1:
        rgb = cv2.resize(rgb, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return "data:image/jpeg;base64," + base64.b64encode(_jpeg(rgb).read()).decode()


def _preview(bgr: np.ndarray) -> ContentFile:
    h, w = bgr.shape[:2]
    s = min(1.0, PREVIEW_LONG_SIDE / max(h, w))
    small = cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else bgr
    return _jpeg(cv2.cvtColor(small, cv2.COLOR_BGR2RGB), quality=85)


def _read(upload) -> bytes:
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    if upload.size > limit:
        raise BadPhoto(f"{upload.name}: larger than {settings.MAX_UPLOAD_MB} MB")
    return upload.read()


def analyse(upload) -> Analysis:
    """Decode one uploaded photograph and run the full pipeline on it."""
    data = _read(upload)
    t0 = time.perf_counter()
    try:
        bgr = load_image(data)
    except (UnidentifiedImageError, OSError, ValueError) as e:
        raise BadPhoto(f"{upload.name}: not a readable photograph ({e.__class__.__name__})") from e
    processed = get_engine().process(bgr)
    return Analysis(
        processed=processed,
        preview=_preview(bgr),
        image_size=(bgr.shape[1], bgr.shape[0]),
        filename=upload.name[:255],
        elapsed_ms=round((time.perf_counter() - t0) * 1000),
    )


# ------------------------------------------------------------------ gallery
def templates(exclude_cow: int | None = None) -> tuple[list[str], list[int], np.ndarray]:
    """One template per cow: the re-normalised mean of its enrolment embeddings (as `MuzzleID._templates`)."""
    groups: dict[int, tuple[str, list[np.ndarray]]] = {}
    rows = MuzzlePhoto.objects.values_list("cow_id", "cow__animal_id", "embedding").order_by("cow__animal_id")
    for cow_pk, animal_id, emb in rows:
        if cow_pk == exclude_cow:
            continue
        groups.setdefault(cow_pk, (animal_id, []))[1].append(np.frombuffer(bytes(emb), dtype="<f4"))
    if not groups:
        return [], [], np.zeros((0, 128), dtype=np.float32)
    pks = list(groups)
    names = [groups[p][0] for p in pks]
    t = np.stack([np.mean(groups[p][1], axis=0) for p in pks])
    return names, pks, t / np.linalg.norm(t, axis=1, keepdims=True)


def rank(embedding: np.ndarray, top_k: int = 3, exclude_cow: int | None = None) -> list[Match]:
    names, pks, t = templates(exclude_cow)
    if not names:
        return []
    sims = t @ embedding
    order = np.argsort(-sims)[:top_k]
    return [Match(names[i], pks[i], round(float(sims[i]), 4)) for i in order]


# ------------------------------------------------------------------ operations
def _attempt(kind: str, a: Analysis, **fields) -> Attempt:
    p = a.processed
    attempt = Attempt(
        kind=kind,
        image_size=list(a.image_size),
        filename=a.filename,
        elapsed_ms=a.elapsed_ms,
        box=[round(v, 1) for v in p.detection.box] if p else None,
        detector_conf=round(p.detection.conf, 4) if p else None,
        **fields,
    )
    attempt.photo.save(a.preview.name, a.preview, save=False)
    if p:
        crop = _jpeg(p.crop, quality=92)
        attempt.crop.save(crop.name, crop, save=False)
    attempt.save()
    return attempt


def detect(upload) -> tuple[Attempt, Analysis]:
    a = analyse(upload)
    outcome = Attempt.Outcome.DETECTED if a.processed else Attempt.Outcome.NO_MUZZLE
    return _attempt(Attempt.Kind.DETECT, a, outcome=outcome), a


def identify(upload, expected_animal_id: str = "") -> Attempt:
    a = analyse(upload)
    thr = threshold(get_engine())
    fields = {"threshold": round(thr, 4), "expected_animal_id": expected_animal_id[:40]}
    if a.processed is None:
        return _attempt(Attempt.Kind.IDENTIFY, a, outcome=Attempt.Outcome.NO_MUZZLE, **fields)
    matches = rank(a.processed.embedding)
    if not matches:
        return _attempt(Attempt.Kind.IDENTIFY, a, outcome=Attempt.Outcome.EMPTY, **fields)
    best = matches[0]
    accepted = best.similarity >= thr
    return _attempt(
        Attempt.Kind.IDENTIFY,
        a,
        outcome=Attempt.Outcome.MATCHED if accepted else Attempt.Outcome.UNKNOWN,
        matched_cow_id=best.cow_pk if accepted else None,
        best_animal_id=best.animal_id,
        similarity=best.similarity,
        candidates=[{"animal_id": m.animal_id, "similarity": m.similarity} for m in matches],
        **fields,
    )


def enroll(animal_id: str, uploads, name: str = "") -> dict:
    """Add photographs of one cow to the database (creating the cow if needed).

    Returns per-photograph results and, when the new muzzle already matches a *different* enrolled
    cow above the threshold, a warning: the same animal may be getting a second ID.
    """
    animal_id = animal_id.strip()
    if not animal_id:
        raise BadPhoto("give the cow an ID")
    analyses = [analyse(u) for u in uploads]
    usable = [a for a in analyses if a.processed]
    existing = Cow.objects.filter(animal_id=animal_id).first()

    lookalike = None
    if usable:
        mean = np.mean([a.processed.embedding for a in usable], axis=0)
        mean /= np.linalg.norm(mean)
        others = rank(mean, top_k=1, exclude_cow=existing.pk if existing else None)
        thr = threshold(get_engine())
        if others and others[0].similarity >= thr:
            lookalike = {"animal_id": others[0].animal_id, "similarity": others[0].similarity, "threshold": round(thr, 4)}

    created = False
    photo_for: dict[int, MuzzlePhoto] = {}  # id(analysis) -> stored photograph
    if usable:
        with transaction.atomic():
            cow, created = Cow.objects.get_or_create(
                animal_id=animal_id, defaults={"name": name.strip()[:80], "source": Cow.Source.ENROLLED}
            )
            for a in usable:
                p = a.processed
                mp = MuzzlePhoto(
                    cow=cow,
                    box=[round(v, 1) for v in p.detection.box],
                    image_size=list(a.image_size),
                    detector_conf=round(p.detection.conf, 4),
                    embedding=MuzzlePhoto.pack(p.embedding),
                )
                mp.photo.save(a.preview.name, a.preview, save=False)
                crop = _jpeg(p.crop, quality=92)
                mp.crop.save(crop.name, crop, save=False)
                mp.save()
                photo_for[id(a)] = mp
    else:
        cow = existing

    return {
        "cow": cow,
        "created": created,
        "results": [
            {
                "filename": a.filename,
                "muzzle_found": a.processed is not None,
                "photo": photo_for.get(id(a)),
                "elapsed_ms": a.elapsed_ms,
            }
            for a in analyses
        ],
        "lookalike": lookalike,
    }
