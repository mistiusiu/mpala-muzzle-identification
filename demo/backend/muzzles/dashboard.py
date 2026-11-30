"""Numbers for the Unfold admin dashboard (templates/admin/index.html)."""

from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from .models import Attempt, Cow
from .runtime import EngineUnavailable, get_engine, loaded_from, threshold


def _pct(num: int, den: int) -> str:
    return f"{num / den:.0%}" if den else "—"


def dashboard_callback(request, context):
    identify = Attempt.objects.filter(kind=Attempt.Kind.IDENTIFY)
    graded = [a.correct for a in identify.exclude(expected_animal_id="")[:500]]
    graded = [g for g in graded if g is not None]
    try:
        engine = get_engine()
        model = {
            "ready": True,
            "threshold": f"{threshold(engine):.4f}",
            "rule": engine.cfg["matching"]["threshold_rule"],
            "embedder": engine.cfg["embedder"]["model"],
            "weights": str(loaded_from()),
        }
    except EngineUnavailable:
        model = {"ready": False}

    recent = Attempt.objects.select_related("matched_cow")[:8]
    context.update(
        {
            "kpis": [
                {"title": "Cows in the database", "value": Cow.objects.count(),
                 "footer": f"{Cow.objects.filter(source=Cow.Source.ENROLLED).count()} enrolled live",
                 "href": reverse("admin:muzzles_cow_changelist")},
                {"title": "Identifications", "value": identify.count(),
                 "footer": f"{identify.filter(outcome=Attempt.Outcome.MATCHED).count()} matched, "
                           f"{identify.filter(outcome=Attempt.Outcome.UNKNOWN).count()} rejected",
                 "href": reverse("admin:muzzles_attempt_changelist") + "?kind__exact=identify"},
                {"title": "Muzzle detections", "value": Attempt.objects.exclude(box=None).count(),
                 "footer": f"{Attempt.objects.filter(outcome=Attempt.Outcome.NO_MUZZLE).count()} photographs with no muzzle",
                 "href": reverse("admin:muzzles_attempt_changelist")},
                {"title": "Correct on sample photos", "value": _pct(sum(graded), len(graded)),
                 "footer": f"{len(graded)} graded identifications",
                 "href": reverse("admin:muzzles_attempt_changelist") + "?kind__exact=identify"},
            ],
            "model": model,
            "recent": {
                "headers": ["When", "Step", "Outcome", "Closest cow", "Similarity", "ms"],
                "rows": [
                    [
                        format_html('<a href="{}">{}</a>', reverse("admin:muzzles_attempt_change", args=[a.pk]),
                                    timezone.localtime(a.created_at).strftime("%d %b %H:%M:%S")),
                        a.get_kind_display(),
                        a.get_outcome_display(),
                        a.best_animal_id or "—",
                        f"{a.similarity:.3f}" if a.similarity is not None else "—",
                        a.elapsed_ms or "—",
                    ]
                    for a in recent
                ],
            },
        }
    )
    return context
