#!/bin/sh
# ─────────────────────────────────────────────────────────
#  MPALA live demo: container entrypoint (runs before CMD)
#
#  1. weights   use the ones baked into the image, else fetch them into
#               /data/weights (a local copy mounted at /weights-src, then
#               Google Drive via MPALA_DRIVE_FOLDER_ID). Verified by SHA-256.
#  2. migrate   SQLite in /data
#  3. seed      the Week 4 demo gallery (idempotent; SEED_GALLERY=false skips)
#  4. admin     superuser from DJANGO_SUPERUSER_USERNAME / _PASSWORD, if set
# ─────────────────────────────────────────────────────────
set -e

echo "==> [1/4] Model weights"
python manage.py fetch_weights

echo "==> [2/4] Migrating the database"
python manage.py migrate --noinput

if [ "${SEED_GALLERY:-true}" = "true" ]; then
    echo "==> [3/4] Seeding the Week 4 demo gallery"
    python manage.py seed_gallery
else
    echo "==> [3/4] Not seeding (SEED_GALLERY=false)"
fi

echo "==> [4/4] Admin console user"
python manage.py ensure_admin

echo "==> Starting: $*"
exec "$@"
