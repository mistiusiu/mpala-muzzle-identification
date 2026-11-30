import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from muzzles.weights import WeightsError, fetch, load_lock, resolve


class Command(BaseCommand):
    help = "Use the weights baked into the image, or fetch them (local copy, then Google Drive) into the data volume."

    def add_arguments(self, parser):
        parser.add_argument("--drive-folder", default=os.environ.get("MPALA_DRIVE_FOLDER_ID"))

    def handle(self, *args, drive_folder=None, **opts):
        lock = load_lock()
        found = resolve(settings.WEIGHTS_DIRS, lock, full=True)
        if found:
            self.stdout.write(f"weights verified in {found}")
            return
        dest = settings.DATA_DIR / "weights"
        sources = [*settings.WEIGHTS_SOURCES, *(d for d in settings.WEIGHTS_DIRS if d != dest)]
        try:
            fetch(dest, lock, local_sources=sources, folder_id=drive_folder, log=self.stdout.write)
        except WeightsError as e:
            raise CommandError(str(e)) from e
