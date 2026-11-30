"""One MuzzleEngine per process, loaded on first use (or by gunicorn's post_worker_init hook)."""

import logging
import threading
import time
from pathlib import Path

from django.conf import settings

from .engine import MuzzleEngine
from .weights import load_lock, problems, resolve

log = logging.getLogger(__name__)

_engine: MuzzleEngine | None = None
_weights_dir: Path | None = None
_lock = threading.Lock()


class EngineUnavailable(RuntimeError):
    pass


def weights_dir() -> Path | None:
    return resolve(settings.WEIGHTS_DIRS, load_lock(), full=False)


def get_engine() -> MuzzleEngine:
    global _engine, _weights_dir
    if _engine is not None:
        return _engine
    with _lock:
        if _engine is None:
            found = weights_dir()
            if found is None:
                details = {str(d): problems(d, load_lock(), full=False) for d in settings.WEIGHTS_DIRS}
                raise EngineUnavailable(f"no complete weights directory; looked in {details}")
            t0 = time.perf_counter()
            _engine = MuzzleEngine(found)
            _weights_dir = found
            log.info("muzzle engine loaded from %s in %.1fs", found, time.perf_counter() - t0)
    return _engine


def loaded_from() -> Path | None:
    return _weights_dir


def threshold(engine: MuzzleEngine) -> float:
    mode = str(settings.MATCH_THRESHOLD).strip().lower()
    if mode == "strict":
        return engine.threshold
    if mode == "balanced":
        return engine.threshold_balanced
    return float(mode)
