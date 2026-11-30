"""Optional library of field photographs (MPALA_SAMPLES_DIR/<animal_id>/<photo>) for the presenter.

The photographs are read from a mounted folder, never baked into the image, and thumbnails are
re-encoded without EXIF so GPS tags do not leave the server.
"""

import io
import os
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageOps

from .engine import load_image  # noqa: F401  (registers the HEIC opener)

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif"}
MAX_PER_ANIMAL = 24


def root() -> Path | None:
    d = settings.SAMPLES_DIR
    return d if d and d.is_dir() else None


def _visible(p: Path) -> bool:
    return not p.name.startswith((".", "_"))


def animals() -> dict[str, list[str]]:
    r = root()
    if r is None:
        return {}
    out = {}
    for d in sorted(p for p in r.iterdir() if p.is_dir() and _visible(p)):
        # unreadable files are skipped: on a bind mount the container user may not own them
        photos = sorted(
            p.name for p in d.iterdir() if p.suffix.lower() in PHOTO_EXT and _visible(p) and os.access(p, os.R_OK)
        )
        if photos:
            out[d.name] = photos[:MAX_PER_ANIMAL]
    return out


def path(animal_id: str, name: str) -> Path | None:
    """The photograph, only if it is one `animals()` lists (no path tricks)."""
    if animal_id not in (listing := animals()) or name not in listing[animal_id]:
        return None
    return root() / animal_id / name


@lru_cache(maxsize=512)
def thumbnail(p: Path, mtime: float, side: int = 360) -> bytes:
    im = ImageOps.exif_transpose(Image.open(p))
    im.draft("RGB", (side * 2, side * 2))
    im = im.convert("RGB")
    im.thumbnail((side, side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return buf.getvalue()
