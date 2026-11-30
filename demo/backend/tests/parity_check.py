"""Compare the ONNX engine with the notebook's PyTorch module on real photographs.

Not part of the test suite (it needs torch, ultralytics and the field photographs):

    python demo/backend/tests/parity_check.py --bundle models/deploy \
        --photos "<...>/Cow Muzzle Raw Images/sorted" --n 60

Reports, per photograph, the IoU of the two muzzle boxes and the cosine between the two
embeddings, then identifies held-out photographs of the cows in `gallery_demo.npz`.
"""

import argparse
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from muzzles.engine import MuzzleEngine, load_image  # noqa: E402

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".heic"}


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True, type=Path)
    ap.add_argument("--photos", required=True, type=Path, help="folder with one sub-folder per animal_id")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    sys.path.insert(0, str(args.bundle.resolve()))
    from muzzle_id import MuzzleID  # the notebook's module, torch + ultralytics

    ref = MuzzleID(args.bundle, device="cpu")
    onnx = MuzzleEngine(args.bundle)
    rng = random.Random(args.seed)

    by_animal = {
        d.name: sorted(p for p in d.iterdir() if p.suffix.lower() in PHOTO_EXT)
        for d in sorted(args.photos.iterdir())
        if d.is_dir()
    }
    pool = [p for photos in by_animal.values() for p in photos]
    sample = rng.sample(pool, min(args.n, len(pool)))

    ious, cosines, both_none, only_one = [], [], 0, []
    t_ref = t_onnx = 0.0
    for p in sample:
        bgr = load_image(p)
        t0 = time.perf_counter()
        r = ref.process(bgr)
        t1 = time.perf_counter()
        o = onnx.process(bgr)
        t2 = time.perf_counter()
        t_ref, t_onnx = t_ref + t1 - t0, t_onnx + t2 - t1
        if r is None and o is None:
            both_none += 1
            continue
        if (r is None) != (o is None):
            only_one.append((p.parent.name, p.name, "ref" if r else "onnx"))
            continue
        ious.append(iou(r["box"], o.detection.box))
        cosines.append(float(r["embedding"] @ o.embedding))

    ious, cosines = np.array(ious), np.array(cosines)
    print(f"photographs: {len(sample)} | muzzle in both: {len(ious)} | in neither: {both_none} | in one only: {len(only_one)}")
    for item in only_one:
        print("   detected by one pipeline only:", item)
    print(f"box IoU     min {ious.min():.4f}  median {np.median(ious):.4f}  share >= 0.98: {(ious >= 0.98).mean():.3f}")
    print(f"embedding   min {cosines.min():.5f}  median {np.median(cosines):.5f}  share >= 0.99: {(cosines >= 0.99).mean():.3f}")
    print(f"time/photo  torch {t_ref / len(sample):.2f}s  onnx {t_onnx / len(sample):.2f}s")

    # identification against the Week 4 demo gallery, with the ONNX engine
    with np.load(args.bundle / "gallery_demo.npz") as g:
        gallery = {k[4:]: g[k] for k in g.files}
    names = sorted(gallery)
    templates = np.stack([gallery[n].mean(0) for n in names])
    templates /= np.linalg.norm(templates, axis=1, keepdims=True)
    known = [a for a in names if a in by_animal]
    unknown = [a for a in by_animal if a not in gallery]
    rows = []
    for a in rng.sample(known, min(10, len(known))) + rng.sample(unknown, min(10, len(unknown))):
        for p in by_animal[a][-2:]:  # late photographs of each cow, the least likely to be enrolment shots
            o = onnx.process(p)
            if o is None:
                continue
            sims = templates @ o.embedding
            best = int(sims.argmax())
            accepted = sims[best] >= onnx.threshold
            rows.append((a, a in gallery, names[best], float(sims[best]), accepted, accepted and names[best] == a))
    for enrolled in (True, False):
        sub = [r for r in rows if r[1] == enrolled]
        if sub:
            print(f"{'enrolled' if enrolled else 'never enrolled'} cows: {len(sub)} photos | accepted "
                  f"{np.mean([r[4] for r in sub]):.2f} | correct {np.mean([r[5] for r in sub]):.2f}")


if __name__ == "__main__":
    main()
