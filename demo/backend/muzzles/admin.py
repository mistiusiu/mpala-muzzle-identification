from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.db.models import Count, Prefetch
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.contrib.filters.admin import RangeNumericFilter
from unfold.decorators import display
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from .models import Attempt, Cow, MuzzlePhoto

admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass


def thumb(field, size=56):
    if not field:
        return "—"
    return format_html(
        '<img src="{}" style="width:{}px;height:{}px;object-fit:cover;border-radius:6px" alt="">', field.url, size, size
    )


class MuzzlePhotoInline(TabularInline):
    model = MuzzlePhoto
    extra = 0
    can_delete = True
    fields = ["crop_preview", "photo_preview", "detector_conf", "created_at"]
    readonly_fields = fields
    tab = True

    def has_add_permission(self, request, obj=None):
        return False  # photographs are added through the enrolment step, which computes the embedding

    @display(description="Enhanced crop")
    def crop_preview(self, obj):
        return thumb(obj.crop, 72)

    @display(description="Photograph")
    def photo_preview(self, obj):
        return thumb(obj.photo, 72)


@admin.register(Cow)
class CowAdmin(ModelAdmin):
    list_display = ["animal_id", "name", "source_badge", "photo_count", "crop_preview", "created_at"]
    list_filter = ["source"]
    search_fields = ["animal_id", "name", "notes"]
    readonly_fields = ["source", "created_at", "updated_at"]
    fields = ["animal_id", "name", "notes", "source", "created_at", "updated_at"]
    inlines = [MuzzlePhotoInline]
    list_filter_submit = True

    def get_queryset(self, request):
        with_crop = Prefetch("photos", queryset=MuzzlePhoto.objects.exclude(crop=""), to_attr="cropped")
        return super().get_queryset(request).annotate(n_photos=Count("photos")).prefetch_related(with_crop)

    def has_add_permission(self, request):
        return False  # a cow without an embedding cannot be matched; enrol from the demo instead

    @display(description="Source", label={"seed": "info", "enrolled": "success"})
    def source_badge(self, obj):
        return obj.source, obj.get_source_display()

    @display(description="Embeddings", ordering="n_photos")
    def photo_count(self, obj):
        return obj.n_photos

    @display(description="Muzzle")
    def crop_preview(self, obj):
        cropped = getattr(obj, "cropped", None) or []
        return thumb(cropped[0].crop if cropped else None)


@admin.register(MuzzlePhoto)
class MuzzlePhotoAdmin(ModelAdmin):
    list_display = ["__str__", "cow", "crop_preview", "photo_preview", "detector_conf", "created_at"]
    list_filter = ["cow__source"]
    search_fields = ["cow__animal_id"]
    readonly_fields = ["cow", "crop_preview", "photo_preview", "box", "image_size", "detector_conf", "created_at"]
    fields = readonly_fields
    list_select_related = ["cow"]

    def has_add_permission(self, request):
        return False

    @display(description="Enhanced crop")
    def crop_preview(self, obj):
        return thumb(obj.crop, 96)

    @display(description="Photograph")
    def photo_preview(self, obj):
        return thumb(obj.photo, 96)


@admin.register(Attempt)
class AttemptAdmin(ModelAdmin):
    list_display = [
        "created_at",
        "kind_badge",
        "outcome_badge",
        "crop_preview",
        "best_animal_id",
        "similarity",
        "expected_animal_id",
        "correct_badge",
        "elapsed_ms",
    ]
    list_filter = ["kind", "outcome", ("similarity", RangeNumericFilter)]
    list_filter_submit = True
    search_fields = ["best_animal_id", "expected_animal_id", "filename"]
    date_hierarchy = "created_at"
    readonly_fields = [
        "kind",
        "outcome",
        "photo_preview",
        "crop_preview",
        "filename",
        "box",
        "image_size",
        "detector_conf",
        "matched_cow",
        "best_animal_id",
        "similarity",
        "threshold",
        "candidates",
        "expected_animal_id",
        "elapsed_ms",
        "created_at",
    ]
    fieldsets = [
        ("Photograph", {"fields": ["kind", "outcome", "photo_preview", "crop_preview", "filename", "elapsed_ms"]}),
        ("Detection", {"fields": ["box", "image_size", "detector_conf"]}),
        (
            "Identification",
            {"fields": ["matched_cow", "best_animal_id", "similarity", "threshold", "candidates", "expected_animal_id"]},
        ),
        (None, {"fields": ["created_at"]}),
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @display(description="Step", label={"detect": "info", "identify": "primary"})
    def kind_badge(self, obj):
        return obj.kind, obj.get_kind_display()

    @display(
        description="Outcome",
        label={"detected": "info", "matched": "success", "unknown": "warning", "no_muzzle": "danger", "empty": "danger"},
    )
    def outcome_badge(self, obj):
        return obj.outcome, obj.get_outcome_display()

    @display(description="Correct", label={"yes": "success", "no": "danger", "—": "info"})
    def correct_badge(self, obj):
        c = obj.correct
        return ("—", "—") if c is None else (("yes", "Correct") if c else ("no", "Wrong"))

    @display(description="Crop")
    def crop_preview(self, obj):
        return thumb(obj.crop)

    @display(description="Photograph")
    def photo_preview(self, obj):
        if not obj.photo:
            return "—"
        return format_html('<img src="{}" style="max-width:520px;border-radius:8px" alt="">', obj.photo.url)
