# MPALA live demo

The Live Demo section of the Week 4 notebook
(`(DSA4050_FS26)_Robustness_Testing,_Latency_&_Final_Evaluation`) as a web app: five steps that
can be run on their own but share one herd database.

| Step | What it shows |
|---|---|
| 1. Detect the muzzle | YOLOv8s box, the padded square crop, and the CLAHE + unsharp-mask crop the embedder sees |
| 2. Find a cow in the database | A photograph of an enrolled cow is matched to it (cosine similarity ≥ threshold) |
| 3. Reject a cow not in the database | An unenrolled cow comes back as *unknown*, not as its nearest look-alike |
| 4. Enroll a new cow | Three photographs → one template (mean embedding); no retraining. Step 3's photograph carries over |
| 5. Identify the newly enrolled cow | A further photograph of that cow is now found |

> React + Vite + Tailwind · Django 6.1 + Unfold admin · ONNX Runtime · SQLite · one Docker image

The database starts with the 47 cows the notebook enrolled (`gallery_demo.npz`). **L36** is left out,
because the notebook enrolled it live in Scenario 3, so the demo can repeat that scenario.

## Run it

The weights are not in git. Put the Week 4 bundle in `models/deploy/` (the notebook writes it to
`MyDrive/MPALA_CLAHE/deploy`), then:

```bash
cd demo
cp .env.example .env              # set DJANGO_SECRET_KEY and the admin password
docker compose up --build -d
```

| What | Where |
|---|---|
| Live demo | http://localhost:8000 |
| Admin console (Unfold) | http://localhost:8000/admin/ (user and password from `.env`) |
| API status | http://localhost:8000/api/status/ |

To browse the field photographs from the UI (handy on stage), set `MPALA_SAMPLES_HOST_DIR` in
`.env` to the `sorted/` folder (one sub-folder per `animal_id`) and add the override:

```bash
docker compose -f compose.yaml -f compose.samples.yaml up --build -d
```

The photographs are mounted read-only and never enter the image. The container runs as a
non-root user, so the files must be world-readable (`chmod -R a+rX <folder>`); any it cannot
read are left out of the library. Thumbnails and stored
previews are re-encoded without EXIF, so GPS tags stay on the server.

## Where the weights come from

`backend/weights.lock.json` pins the four files the demo needs (the two ONNX networks,
`muzzle_pipeline.json` and `gallery_demo.npz`) by size and SHA-256. A file that does not match is
never loaded.

| Mode | How | When |
|---|---|---|
| **Bundled** (`--target bundled`, compose default) | Copied from `models/deploy` into the image at build time | Local builds; CI after it downloads the files |
| **Runtime** (`--target runtime`, the Dockerfile default) | The entrypoint downloads them into the `/data` volume on first start, then reuses them | Pull the image and start it anywhere; set `MPALA_IMAGE_TARGET=runtime` |

The runtime download and CI both use `MPALA_DRIVE_FOLDER_ID`: the ID of the Drive folder
`MyDrive/MPALA_CLAHE/deploy`, which must be shared as *anyone with the link can view*. A folder
mounted at `/weights-src` is tried first (`-v ./models/deploy:/weights-src:ro`); either way the
files are copied into the volume once and the source is not needed again.

```bash
python demo/backend/muzzles/weights.py verify models/deploy        # check a bundle against the lock
python demo/backend/muzzles/weights.py fetch --dest models/deploy  # download it (needs gdown)
```

If the notebook is re-run and the bundle changes, update the sizes and hashes in the lock.

### CI

`.github/workflows/demo-image.yml` runs the backend tests, fetches the weights from Drive (cached
per lock version) and builds both images on every push that touches `demo/`. Pushes to `main`
also publish them to GHCR as `mpala-demo:latest` (bundled) and `mpala-demo:runtime`. The Drive
folder ID is in the workflow; a repository variable `MPALA_DRIVE_FOLDER_ID` overrides it.

## How it relates to the notebook

`backend/muzzles/engine.py` is a port of `models/deploy/muzzle_id.py`. It runs the same steps
through the ONNX exports with ONNX Runtime, so the image needs no PyTorch or Ultralytics and is
about 2 GB smaller. The steps are: reduced-scale decode, Ultralytics' rectangular letterbox,
highest-confidence box, square crop with 10% padding, CLAHE, resize to 300, thresholded unsharp
mask, antialiased resize to 224, ResNet50 to 128-d, then cosine similarity against per-cow mean
templates.

`backend/tests/parity_check.py` compares the two pipelines on the field photographs. On
60 random photographs they agreed on which photographs contain a muzzle in all 60. Box IoU was
≥ 0.996 and embedding cosine ≥ 0.998 (median 1.000). ONNX ran at 0.29 s per photograph against
1.10 s for PyTorch on CPU.

The threshold is the notebook's deployed one: 0.6848, set for a 1% false-positive identification
rate (FPIR) on the validation animals. Set `MPALA_THRESHOLD=balanced` (0.5608) or a number to
change it. At the strict threshold the notebook measured, on the test animals:
- 64% of single photographs of enrolled cows identified correctly;
- 6.1% of unseen cows wrongly accepted.

Expect the same behaviour live.

## Develop

```bash
# backend (Python 3.14, poetry)
cd demo/backend
poetry install --with test
DJANGO_DEBUG=true poetry run python manage.py migrate
DJANGO_DEBUG=true poetry run python manage.py seed_gallery
DJANGO_DEBUG=true poetry run python manage.py runserver        # :8000
DJANGO_DEBUG=true poetry run pytest

# frontend (Node 24, pnpm), proxies /api, /admin, /static and /media to :8000
cd demo/frontend
pnpm install
pnpm dev                                                       # :5173
```

From the repository the backend finds the weights in `models/deploy` by itself.
