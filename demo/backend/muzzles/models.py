import numpy as np
from django.db import models

EMB_DIM = 128


class Cow(models.Model):
    class Source(models.TextChoices):
        SEED = "seed", "Week 4 demo gallery"
        ENROLLED = "enrolled", "Enrolled in the live demo"

    animal_id = models.CharField(max_length=40, unique=True, help_text="Ear tag or herd ID, e.g. L36 or 008.")
    name = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.ENROLLED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["animal_id"]

    def __str__(self):
        return f"{self.animal_id} ({self.name})" if self.name else self.animal_id


class MuzzlePhoto(models.Model):
    """One enrolment photograph and its 128-d embedding. Seeded cows carry embeddings only."""

    cow = models.ForeignKey(Cow, on_delete=models.CASCADE, related_name="photos")
    photo = models.ImageField(upload_to="enrol/photos/%Y/%m/", blank=True, help_text="Downscaled, EXIF removed.")
    crop = models.ImageField(upload_to="enrol/crops/%Y/%m/", blank=True, help_text="Enhanced 300 x 300 muzzle crop.")
    box = models.JSONField(null=True, blank=True, help_text="x1, y1, x2, y2 in pixels of the original photograph.")
    image_size = models.JSONField(null=True, blank=True, help_text="Width, height of the original photograph.")
    detector_conf = models.FloatField(null=True, blank=True)
    embedding = models.BinaryField(editable=False)  # 128 float32, little-endian
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["cow__animal_id", "created_at"]
        verbose_name = "enrolment photograph"

    def __str__(self):
        return f"{self.cow.animal_id} #{self.pk}"

    @property
    def vector(self) -> np.ndarray:
        return np.frombuffer(bytes(self.embedding), dtype="<f4")

    @staticmethod
    def pack(vector: np.ndarray) -> bytes:
        v = np.asarray(vector, dtype="<f4").reshape(-1)
        if v.shape != (EMB_DIM,):
            raise ValueError(f"expected {EMB_DIM} values, got {v.shape}")
        return v.tobytes()


class Attempt(models.Model):
    """Every photograph sent to the detect or identify step, kept for the demo log."""

    class Kind(models.TextChoices):
        DETECT = "detect", "Detect muzzle"
        IDENTIFY = "identify", "Identify cow"

    class Outcome(models.TextChoices):
        DETECTED = "detected", "Muzzle found"
        MATCHED = "matched", "Matched an enrolled cow"
        UNKNOWN = "unknown", "Rejected: not in the database"
        NO_MUZZLE = "no_muzzle", "No muzzle found"
        EMPTY = "empty", "Database empty"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    outcome = models.CharField(max_length=12, choices=Outcome.choices)
    photo = models.ImageField(upload_to="attempts/photos/%Y/%m/", blank=True)
    crop = models.ImageField(upload_to="attempts/crops/%Y/%m/", blank=True)
    box = models.JSONField(null=True, blank=True)
    image_size = models.JSONField(null=True, blank=True)
    detector_conf = models.FloatField(null=True, blank=True)
    matched_cow = models.ForeignKey(Cow, null=True, blank=True, on_delete=models.SET_NULL, related_name="matches")
    best_animal_id = models.CharField(max_length=40, blank=True, help_text="Closest cow, accepted or not.")
    similarity = models.FloatField(null=True, blank=True)
    threshold = models.FloatField(null=True, blank=True)
    candidates = models.JSONField(default=list, blank=True)
    expected_animal_id = models.CharField(
        max_length=40, blank=True, help_text="The true cow, when the photograph came from the sample library."
    )
    filename = models.CharField(max_length=255, blank=True)
    elapsed_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "detection or identification"
        verbose_name_plural = "detections and identifications"

    def __str__(self):
        return f"{self.get_kind_display()} #{self.pk}: {self.get_outcome_display()}"

    @property
    def correct(self) -> bool | None:
        """Right answer, when the true cow is known: the right cow, or a rejection of a cow not enrolled."""
        if self.kind != self.Kind.IDENTIFY or not self.expected_animal_id or self.outcome == self.Outcome.NO_MUZZLE:
            return None
        if self.outcome == self.Outcome.MATCHED:
            return self.best_animal_id == self.expected_animal_id
        enrolled = Cow.objects.filter(animal_id=self.expected_animal_id, created_at__lte=self.created_at).exists()
        return not enrolled
