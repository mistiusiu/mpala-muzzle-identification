import io

import numpy as np
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from muzzles.engine import Detection, Processed


class FakeEngine:
    """Stands in for the ONNX networks: a photograph's colour decides its 'muzzle'.

    Black photographs have no muzzle; otherwise the embedding is one-hot on the red channel,
    so two photographs of the same colour are the same cow (similarity 1) and different
    colours are different cows (similarity 0).
    """

    threshold = 0.6848
    threshold_balanced = 0.5608
    cfg = {
        "matching": {"threshold_rule": "FPIR 1% on validation animals", "enroll_images": 3},
        "embedder": {"model": "fake"},
        "test_metrics": {},
    }

    def process(self, bgr):
        if bgr.mean() < 5:
            return None
        v = np.zeros(128, dtype=np.float32)
        v[int(bgr[..., 2].mean()) // 2] = 1
        h, w = bgr.shape[:2]
        crop = np.full((300, 300, 3), 128, dtype=np.uint8)
        return Processed(v, Detection((w * 0.25, h * 0.25, w * 0.75, h * 0.75), 0.9), crop, crop, (w, h))


@pytest.fixture(autouse=True)
def fake_engine(monkeypatch, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.ALLOWED_HOSTS = ["testserver"]
    engine = FakeEngine()
    for target in ("muzzles.services.get_engine", "muzzles.views.get_engine"):
        monkeypatch.setattr(target, lambda: engine)
    return engine


def photo(rgb=(200, 40, 40), name="cow.jpg", size=(64, 48)) -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", size, rgb).save(buf, "JPEG", quality=95)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")
