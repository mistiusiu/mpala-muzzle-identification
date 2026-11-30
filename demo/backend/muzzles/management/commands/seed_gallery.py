import os

import numpy as np
from django.core.management.base import BaseCommand
from django.db import transaction

from muzzles.models import Cow, MuzzlePhoto
from muzzles.runtime import weights_dir


class Command(BaseCommand):
    help = "Load the cows the Week 4 notebook enrolled (gallery_demo.npz) into the database. Idempotent."

    def add_arguments(self, parser):
        parser.add_argument(
            "--exclude",
            default=os.environ.get("MPALA_SEED_EXCLUDE", "L36"),
            help="Comma-separated IDs to leave out. L36 by default: the notebook enrolled it live in "
            "Scenario 3, so the demo can do the same.",
        )
        parser.add_argument("--reset", action="store_true", help="Remove the seeded cows first.")

    def handle(self, *args, exclude="", reset=False, **opts):
        d = weights_dir()
        if d is None:
            self.stderr.write("no weights directory yet; run fetch_weights first")
            return
        skip = {s.strip() for s in exclude.split(",") if s.strip()}
        with np.load(d / "gallery_demo.npz") as g:
            gallery = {k[4:]: g[k] for k in g.files if k.startswith("id::")}
        added = 0
        with transaction.atomic():
            if reset:
                Cow.objects.filter(source=Cow.Source.SEED).delete()
            for animal_id, embs in sorted(gallery.items()):
                if animal_id in skip or Cow.objects.filter(animal_id=animal_id).exists():
                    continue
                cow = Cow.objects.create(animal_id=animal_id, source=Cow.Source.SEED)
                MuzzlePhoto.objects.bulk_create(MuzzlePhoto(cow=cow, embedding=MuzzlePhoto.pack(e)) for e in embs)
                added += 1
        self.stdout.write(
            f"seeded {added} cows from {d / 'gallery_demo.npz'} ({len(gallery)} in the file, skipped {sorted(skip)})"
        )
