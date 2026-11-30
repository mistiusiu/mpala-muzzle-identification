# syntax=docker/dockerfile:1
#
# MPALA live demo: React frontend + Django/Unfold backend + ONNX models in ONE image.
# Build context is the repository root (the weights live in models/deploy):
#
#   docker build -f demo/Dockerfile --target bundled .   # weights baked in (local build or CI)
#   docker build -f demo/Dockerfile .                    # = runtime: weights fetched at start-up
#
#   frontend   node: pnpm install from the lockfile, `tsc` + `vite build` -> dist/
#   base       python + the non-root `app` user
#   builder    poetry, the locked dependencies installed into /opt/venv
#   weights    the four locked files from models/deploy, SHA-256 checked
#   app        base + /opt/venv + Django + the built SPA; static files collected
#   bundled    app + the weights at /opt/mpala/weights (no network needed at start-up)
#   runtime    app alone; the entrypoint fetches the weights into the /data volume
#              (a copy mounted at /weights-src, else Google Drive via MPALA_DRIVE_FOLDER_ID)

FROM node:24-alpine AS frontend
WORKDIR /src
RUN corepack enable
COPY demo/frontend/package.json demo/frontend/pnpm-lock.yaml ./
# Exactly the lockfile: a package.json edited without `pnpm install` fails here.
RUN pnpm install --frozen-lockfile
COPY demo/frontend/ ./
RUN pnpm build


FROM python:3.14-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app
# libgomp1: ONNX Runtime's CPU kernels use OpenMP.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app --create-home --home-dir /home/app --shell /usr/sbin/nologin app


FROM base AS builder
ENV POETRY_VERSION=2.4.1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false
RUN python -m venv /opt/poetry \
    && /opt/poetry/bin/pip install "poetry==${POETRY_VERSION}" \
    && ln -s /opt/poetry/bin/poetry /usr/local/bin/poetry \
    && python -m venv /opt/venv
COPY demo/backend/pyproject.toml demo/backend/poetry.lock ./
RUN poetry check --lock && poetry install --only main --no-root


FROM base AS weights
COPY demo/backend/weights.lock.json /build/weights.lock.json
COPY demo/backend/muzzles/weights.py /build/muzzles/weights.py
# Named one by one: a missing file stops the build here instead of at start-up.
COPY models/deploy/muzzle_pipeline.json \
     models/deploy/muzzle_detector_yolov8s.onnx \
     models/deploy/muzzle_embedder_resnet50_128d.onnx \
     models/deploy/gallery_demo.npz \
     /build/src/
RUN python /build/muzzles/weights.py fetch --dest /opt/mpala/weights --from /build/src


FROM base AS app
COPY --from=builder /opt/venv /opt/venv
RUN python -m compileall -q -j 0 /opt/venv \
    && python -c "import cv2, onnxruntime, pillow_heif; print('runtime imports ok')"
COPY demo/backend/ ./
COPY --from=frontend /src/dist /app/frontend_dist
RUN sed -i 's/\r$//' entrypoint.sh && chmod +x entrypoint.sh
ENV DJANGO_SETTINGS_MODULE=config.settings \
    MPALA_FRONTEND_DIST=/app/frontend_dist \
    MPALA_DATA_DIR=/data \
    MPALA_WEIGHTS_DIRS=/opt/mpala/weights:/data/weights
# `check` imports every URLconf and view, so a broken dependency set fails the build, not the
# first start. The placeholders exist only for these two commands.
RUN DJANGO_SECRET_KEY=build-placeholder MPALA_DATA_DIR=/tmp/build-data \
    sh -c 'python manage.py check && python manage.py collectstatic --noinput' \
    && rm -rf /tmp/build-data \
    && python -m compileall -q -j 0 -x '/tests?/' /app \
    && mkdir -p /data && chown app:app /data
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/status/', timeout=4)"
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application"]


FROM app AS bundled
COPY --from=weights /opt/mpala/weights /opt/mpala/weights
USER app


# Last stage = the default target: builds anywhere, even without models/deploy.
FROM app AS runtime
USER app
