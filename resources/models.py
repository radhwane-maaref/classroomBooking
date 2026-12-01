from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .managers import ActiveManager, AllObjectsManager
from .validators import (
    validate_classroom_code,
    validate_inventory_code,
    validate_meaningful_text,
)


class SoftDeleteModel(models.Model):
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ActiveManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False, user=None):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        if user is not None and getattr(user, "pk", None):
            self.deleted_by = user
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])


class Classroom(SoftDeleteModel):
    class RoomType(models.TextChoices):
        LECTURE_ROOM = "LECTURE_ROOM", "Lecture Classroom"
        AMPHITHEATER = "AMPHITHEATER", "Amphitheater"
        COMPUTER_LAB = "COMPUTER_LAB", "Computer Lab"
        SCIENCE_LAB = "SCIENCE_LAB", "Science / Engineering Lab"
        SEMINAR_ROOM = "SEMINAR_ROOM", "Seminar / Conference Room"

    CAPACITY_LIMITS = {
        RoomType.LECTURE_ROOM: (15, 160),
        RoomType.AMPHITHEATER: (60, 600),
        RoomType.COMPUTER_LAB: (10, 80),
        RoomType.SCIENCE_LAB: (8, 60),
        RoomType.SEMINAR_ROOM: (6, 50),
    }

    code = models.CharField(max_length=24, validators=[validate_classroom_code])
    name = models.CharField(max_length=120, validators=[validate_meaningful_text])
    building = models.CharField(max_length=80, validators=[validate_meaningful_text])
    floor = models.IntegerField(default=0, validators=[MinValueValidator(-2), MaxValueValidator(20)])
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(6), MaxValueValidator(600)])
    room_type = models.CharField(max_length=30, choices=RoomType.choices, default=RoomType.LECTURE_ROOM)
    has_projector = models.BooleanField(default=False, verbose_name="Fixed Video Projector")
    has_smartboard = models.BooleanField(default=False, verbose_name="Interactive Smartboard")
    has_air_conditioning = models.BooleanField(default=True, verbose_name="Air Conditioning")
    has_lab_workstations = models.BooleanField(default=False, verbose_name="Dedicated Lab Workstations")
    is_operational = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["building", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=Q(is_deleted=False), name="unique_active_classroom_code"
            ),
            models.UniqueConstraint(
                fields=["name", "building"],
                condition=Q(is_deleted=False),
                name="unique_active_classroom_name_building",
            ),
        ]

    @property
    def is_bookable(self) -> bool:
        return bool(not self.is_deleted and self.is_operational)

    def clean(self):
        super().clean()
        errors = {}
        if self.code:
            self.code = self.code.strip().upper()
            if Classroom.objects.filter(code__iexact=self.code).exclude(pk=self.pk).exists():
                errors["code"] = f"An active classroom with code '{self.code}' already exists."
        if self.name:
            self.name = " ".join(self.name.strip().split())
        if self.building:
            self.building = " ".join(self.building.strip().split())
        if self.name and self.building:
            if (
                Classroom.objects.filter(name__iexact=self.name, building__iexact=self.building)
                .exclude(pk=self.pk)
                .exists()
            ):
                errors["name"] = f"'{self.name}' already exists in '{self.building}'."
        if self.room_type and self.capacity is not None:
            bounds = self.CAPACITY_LIMITS.get(self.room_type)
            if bounds and not (bounds[0] <= self.capacity <= bounds[1]):
                errors["capacity"] = (
                    f"A {self.get_room_type_display()} must have a realistic seating capacity "
                    f"between {bounds[0]} and {bounds[1]} seats."
                )
        if (
            self.room_type in {self.RoomType.COMPUTER_LAB, self.RoomType.SCIENCE_LAB}
            and not self.has_lab_workstations
        ):
            errors["has_lab_workstations"] = (
                f"A {self.get_room_type_display()} requires dedicated lab workstations."
            )
        if self.description and self.description.strip():
            try:
                validate_meaningful_text(self.description)
            except ValidationError as exc:
                errors["description"] = exc.messages
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} — {self.name} ({self.building})"



class Gadget(SoftDeleteModel):
    class Category(models.TextChoices):
        VIDEO_PROJECTOR = "VIDEO_PROJECTOR", "Video Projector"
        LAB_EQUIPMENT = "LAB_EQUIPMENT", "Laboratory Material / Instrument"
        AUDIO_VISUAL = "AUDIO_VISUAL", "Audio / Camera / Conferencing Kit"
        COMPUTING_HARDWARE = "COMPUTING_HARDWARE", "Portable Computing / Tablet Kit"
        MEASUREMENT_DEVICE = "MEASUREMENT_DEVICE", "Scientific Measurement Device"

    class ConditionStatus(models.TextChoices):
        EXCELLENT = "EXCELLENT", "Excellent"
        GOOD = "GOOD", "Good / Ready for Use"
        MAINTENANCE = "MAINTENANCE", "Under Maintenance (Unbookable)"

    inventory_code = models.CharField(max_length=30, validators=[validate_inventory_code])
    name = models.CharField(max_length=120, validators=[validate_meaningful_text])
    category = models.CharField(
        max_length=30, choices=Category.choices, default=Category.VIDEO_PROJECTOR
    )
    brand_model = models.CharField(max_length=100, validators=[validate_meaningful_text])
    storage_location = models.CharField(max_length=120, validators=[validate_meaningful_text])
    condition_status = models.CharField(
        max_length=20, choices=ConditionStatus.choices, default=ConditionStatus.GOOD
    )
    specifications = models.TextField(blank=True)
    safety_and_usage_notes = models.TextField(blank=True)

    class Meta:
        ordering = ["category", "name", "inventory_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["inventory_code"],
                condition=Q(is_deleted=False),
                name="unique_active_gadget_inventory_code",
            ),
        ]

    @property
    def is_bookable(self) -> bool:
        return bool(
            not self.is_deleted and self.condition_status != self.ConditionStatus.MAINTENANCE
        )

    def clean(self):
        super().clean()
        errors = {}
        if self.inventory_code:
            self.inventory_code = self.inventory_code.strip().upper()
            if (
                Gadget.objects.filter(inventory_code__iexact=self.inventory_code)
                .exclude(pk=self.pk)
                .exists()
            ):
                errors["inventory_code"] = (
                    f"An active gadget with inventory tag '{self.inventory_code}' already exists."
                )
        if self.name:
            self.name = " ".join(self.name.strip().split())
        if self.brand_model:
            self.brand_model = " ".join(self.brand_model.strip().split())
        if self.storage_location:
            self.storage_location = " ".join(self.storage_location.strip().split())
        if self.specifications and self.specifications.strip():
            try:
                validate_meaningful_text(self.specifications)
            except ValidationError as exc:
                errors["specifications"] = exc.messages

        notes = (self.safety_and_usage_notes or "").strip()
        if self.category in {self.Category.LAB_EQUIPMENT, self.Category.MEASUREMENT_DEVICE}:
            if len(notes) < 15:
                errors["safety_and_usage_notes"] = (
                    "Laboratory and scientific measurement equipment must include clear safety "
                    "and handling instructions (at least 15 characters)."
                )
            else:
                try:
                    validate_meaningful_text(notes)
                except ValidationError as exc:
                    errors["safety_and_usage_notes"] = exc.messages
        elif notes:
            try:
                validate_meaningful_text(notes)
            except ValidationError as exc:
                errors["safety_and_usage_notes"] = exc.messages

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.inventory_code:
            self.inventory_code = self.inventory_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.inventory_code} — {self.name} ({self.brand_model})"

