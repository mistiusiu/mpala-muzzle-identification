"""ONNX Runtime port of the Week 4 deploy module (`models/deploy/muzzle_id.py`).

photograph -> YOLOv8s muzzle box -> padded square crop -> CLAHE + resize + unsharp mask
-> ResNet50 (SimCLR -> Triplet) 128-d unit embedding.

The notebook ran the same steps through PyTorch and Ultralytics. Here both networks run from
their ONNX exports so the image ships without torch (about 2 GB lighter). Every step mirrors
`muzzle_id.py`; `demo/backend/tests/parity_check.py` compares the two on real photographs.

No Django imports: the parity check and the weights fetcher load this module on its own.
"""

from __future__ import annotations

import io
import json
import os
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

try:  # iPhone photographs arrive as HEIC
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover - optional outside the image
    pass

# Decompression-bomb guard: the field cameras top out at 24 MP, so 80 MP is generous.
Image.MAX_IMAGE_PIXELS = 80_000_000


@dataclass(frozen=True)
class Detection:
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 in pixels of the original photograph
    conf: float


@dataclass
class Processed:
    """One photograph after the full pipeline."""

    embedding: np.ndarray  # (128,) float32, L2-normalised
    detection: Detection
    raw_crop: np.ndarray  # padded square crop before enhancement, RGB uint8
    crop: np.ndarray  # enhanced 300 x 300 crop the embedder saw, RGB uint8
    image_size: tuple[int, int]  # width, height of the decoded photograph


def load_image(source: bytes | str | Path | Image.Image) -> np.ndarray:
    """Bytes, path or PIL image -> BGR ndarray with the EXIF rotation applied (as `muzzle_id.load_image`)."""
    if isinstance(source, (bytes, bytearray)):
        source = Image.open(io.BytesIO(source))
    im = source if isinstance(source, Image.Image) else Image.open(source)
    im = ImageOps.exif_transpose(im)
    return cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)


def crop_square(img: np.ndarray, box, pad: float) -> np.ndarray:
    """Square crop around the box, `pad` of its longer side added on each side, shifted to stay inside."""
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    side = min(int(max(x2 - x1, y2 - y1) * (1 + 2 * pad)), h, w)
    left = int(np.clip(cx - side / 2, 0, w - side))
    top = int(np.clip(cy - side / 2, 0, h - side))
    return img[top : top + side, left : left + side]


def enhance(crop_bgr: np.ndarray, cfg: dict) -> np.ndarray:
    """CLAHE on the LAB L channel, resize to 300, thresholded unsharp mask. BGR in, RGB out."""
    lab = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=cfg["clahe_clip_limit"], tileGridSize=tuple(cfg["clahe_tile_grid"]))
    out = cv2.cvtColor(cv2.merge((clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)
    size = cfg["resize"]
    interp = cv2.INTER_AREA if min(out.shape[:2]) >= size else cv2.INTER_CUBIC
    out = cv2.resize(out, (size, size), interpolation=interp)
    blurred = cv2.GaussianBlur(out, (0, 0), cfg["unsharp_sigma"])
    sharp = cv2.addWeighted(out, 1 + cfg["unsharp_amount"], blurred, -cfg["unsharp_amount"], 0)
    if cfg["unsharp_threshold"] > 0:
        flat = np.abs(out.astype(np.int16) - blurred.astype(np.int16)).max(axis=2) < cfg["unsharp_threshold"]
        sharp[flat] = out[flat]
    return cv2.cvtColor(sharp, cv2.COLOR_BGR2RGB)


def letterbox(img: np.ndarray, size: int, stride: int = 32):
    """Ultralytics' predict-time LetterBox (rect=True on a dynamic model): longest side to `size`,
    padding only up to the next multiple of `stride`, centred, grey 114."""
    h, w = img.shape[:2]
    r = min(size / h, size / w)
    new_w, new_h = max(round(w * r), 1), max(round(h * r), 1)
    dw, dh = (size - new_w) % stride / 2, (size - new_h) % stride / 2
    if (w, h) != (new_w, new_h):
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    img = cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    return img, r, left, top


def resize_antialiased(crops_rgb: np.ndarray, size: int) -> np.ndarray:
    """(n, H, W, 3) uint8 -> (n, 3, size, size) float32 in [0, 1].

    `muzzle_id.embed_crops` uses torch `F.interpolate(..., mode="bilinear", antialias=True)`, a port of
    Pillow's triangle-filter resampler, so Pillow's float ("F") resize reproduces it without torch.
    """
    out = np.empty((len(crops_rgb), 3, size, size), dtype=np.float32)
    for i, crop in enumerate(crops_rgb):
        x = crop.astype(np.float32) / 255
        for c in range(3):
            ch = Image.fromarray(x[:, :, c], mode="F").resize((size, size), Image.Resampling.BILINEAR)
            out[i, c] = np.asarray(ch, dtype=np.float32)
    return out


class MuzzleEngine:
    """Loads the two ONNX networks and `muzzle_pipeline.json` from a weights directory."""

    def __init__(self, weights_dir: str | Path, threads: int | None = None):
        self.dir = Path(weights_dir)
        self.cfg = json.loads((self.dir / "muzzle_pipeline.json").read_text())
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or int(os.environ.get("MPALA_ORT_THREADS", "0"))
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        providers = ["CPUExecutionProvider"]
        self.detector = ort.InferenceSession(str(self.dir / self.cfg["detector"]["onnx"]), opts, providers=providers)
        self.embedder = ort.InferenceSession(str(self.dir / self.cfg["embedder"]["onnx"]), opts, providers=providers)
        e = self.cfg["embedder"]
        self.mean = np.array(e["mean"], dtype=np.float32).reshape(1, 3, 1, 1)
        self.std = np.array(e["std"], dtype=np.float32).reshape(1, 3, 1, 1)
        m = self.cfg["matching"]
        self.threshold = float(m["threshold"])
        self.threshold_balanced = float(m.get("threshold_balanced", self.threshold))

    # ------------------------------------------------------------------ detection
    def detect(self, bgr: np.ndarray) -> Detection | None:
        """Most confident muzzle box in pixels of `bgr`, or None (as `MuzzleID.detect`).

        NMS always keeps the highest-scoring candidate, so the arg-max of the raw head output is the
        box `pred.boxes.conf.argmax()` picks after Ultralytics' NMS.
        """
        d = self.cfg["detector"]
        h, w = bgr.shape[:2]
        scale = min(1.0, d["detect_long_side"] / max(h, w))
        small = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else bgr
        padded, r, left, top = letterbox(small, d["imgsz"])
        x = np.ascontiguousarray(padded[:, :, ::-1].transpose(2, 0, 1))[None].astype(np.float32) / 255
        out = self.detector.run(None, {self.detector.get_inputs()[0].name: x})[0][0]  # (5, anchors)
        i = int(out[4].argmax())
        conf = float(out[4, i])
        if conf < d["conf"]:
            return None
        cx, cy, bw, bh = out[:4, i]
        sh, sw = small.shape[:2]
        x1 = np.clip((cx - bw / 2 - left) / r, 0, sw)
        y1 = np.clip((cy - bh / 2 - top) / r, 0, sh)
        x2 = np.clip((cx + bw / 2 - left) / r, 0, sw)
        y2 = np.clip((cy + bh / 2 - top) / r, 0, sh)
        # back to the full-resolution photograph through normalised coordinates, as the module does
        box = (x1 / sw * w, y1 / sh * h, x2 / sw * w, y2 / sh * h)
        return Detection(tuple(float(v) for v in box), conf)

    # ------------------------------------------------------------------ embedding
    def embed(self, crops_rgb: list[np.ndarray]) -> np.ndarray:
        """Enhanced 300 x 300 RGB crops -> (n, 128) L2-normalised embeddings."""
        x = resize_antialiased(np.stack(crops_rgb), self.cfg["embedder"]["input_size"])
        x = (x - self.mean) / self.std
        emb = self.embedder.run(None, {self.embedder.get_inputs()[0].name: x.astype(np.float32)})[0]
        return emb / np.linalg.norm(emb, axis=1, keepdims=True)

    def process(self, image) -> Processed | None:
        """Photograph -> embedding, box and crops, or None when no muzzle is found."""
        bgr = image if isinstance(image, np.ndarray) else load_image(image)
        det = self.detect(bgr)
        if det is None:
            return None
        raw = crop_square(bgr, det.box, self.cfg["crop"]["pad"])
        crop = enhance(raw, self.cfg["enhance"])
        return Processed(
            embedding=self.embed([crop])[0].astype(np.float32),
            detection=det,
            raw_crop=cv2.cvtColor(raw, cv2.COLOR_BGR2RGB),
            crop=crop,
            image_size=(bgr.shape[1], bgr.shape[0]),
        )
