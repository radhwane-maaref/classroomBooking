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
        LECTURE_ROOM = "LECTURE_ROOM", "Salle de cours"
        AMPHITHEATER = "AMPHITHEATER", "Amphithéâtre"
        COMPUTER_LAB = "COMPUTER_LAB", "Salle informatique"
        SCIENCE_LAB = "SCIENCE_LAB", "Laboratoire scientifique"
        SEMINAR_ROOM = "SEMINAR_ROOM", "Salle de séminaire / conférence"

    CAPACITY_LIMITS = {
        RoomType.LECTURE_ROOM: (15, 160),
        RoomType.AMPHITHEATER: (60, 600),
        RoomType.COMPUTER_LAB: (10, 80),
        RoomType.SCIENCE_LAB: (8, 60),
        RoomType.SEMINAR_ROOM: (6, 50),
    }

    code = models.CharField(max_length=24, validators=[validate_classroom_code], verbose_name="Code salle")
    name = models.CharField(max_length=120, validators=[validate_meaningful_text], verbose_name="Nom de la salle")
    building = models.CharField(max_length=80, validators=[validate_meaningful_text], verbose_name="Bâtiment")
    floor = models.IntegerField(
        default=0,
        validators=[MinValueValidator(-2), MaxValueValidator(20)],
        verbose_name="Étage",
    )
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(6), MaxValueValidator(600)],
        verbose_name="Capacité (places)",
    )
    room_type = models.CharField(
        max_length=30,
        choices=RoomType.choices,
        default=RoomType.LECTURE_ROOM,
        verbose_name="Type de salle",
    )
    has_projector = models.BooleanField(default=False, verbose_name="Vidéoprojecteur fixe")
    has_smartboard = models.BooleanField(default=False, verbose_name="Tableau interactif")
    has_air_conditioning = models.BooleanField(default=True, verbose_name="Climatisation")
    has_lab_workstations = models.BooleanField(default=False, verbose_name="Postes informatiques / paillasses dédiés")
    is_operational = models.BooleanField(default=True, verbose_name="Salle opérationnelle")
    description = models.TextField(blank=True, verbose_name="Description")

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
                errors["code"] = f"Une salle active avec le code « {self.code} » existe déjà."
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
                errors["name"] = f"« {self.name} » existe déjà dans « {self.building} »."
        if self.room_type and self.capacity is not None:
            bounds = self.CAPACITY_LIMITS.get(self.room_type)
            if bounds and not (bounds[0] <= self.capacity <= bounds[1]):
                errors["capacity"] = (
                    f"Un(e) {self.get_room_type_display()} doit avoir une capacité réaliste "
                    f"comprise entre {bounds[0]} et {bounds[1]} places."
                )
        if (
            self.room_type in {self.RoomType.COMPUTER_LAB, self.RoomType.SCIENCE_LAB}
            and not self.has_lab_workstations
        ):
            errors["has_lab_workstations"] = (
                f"Un(e) {self.get_room_type_display()} nécessite des postes ou paillasses dédiés."
            )
        if self.description and self.description.strip():
            try:
                validate_meaningful_text(self.description)
            except ValidationError as exc:
                errors["description"] = exc.messages
        if errors:
            raise ValidationError(errors)

    def delete(self, using=None, keep_parents=False, user=None):
        self.assigned_materials.update(assigned_classroom=None)
        return super().delete(using=using, keep_parents=keep_parents, user=user)

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.code} — {self.name} ({self.building})"


class Gadget(SoftDeleteModel):
    class Category(models.TextChoices):
        VIDEO_PROJECTOR = "VIDEO_PROJECTOR", "Vidéoprojecteur"
        LAB_EQUIPMENT = "LAB_EQUIPMENT", "Matériel / Instrument de laboratoire"
        AUDIO_VISUAL = "AUDIO_VISUAL", "Kit audio / caméra / visioconférence"
        COMPUTING_HARDWARE = "COMPUTING_HARDWARE", "Matériel informatique portable"
        MEASUREMENT_DEVICE = "MEASUREMENT_DEVICE", "Appareil de mesure scientifique"

    class ConditionStatus(models.TextChoices):
        EXCELLENT = "EXCELLENT", "Excellent état"
        GOOD = "GOOD", "Bon état / Prêt à l'emploi"
        MAINTENANCE = "MAINTENANCE", "En maintenance (indisponible)"

    inventory_code = models.CharField(
        max_length=30,
        validators=[validate_inventory_code],
        verbose_name="Code d'inventaire",
    )
    name = models.CharField(
        max_length=120,
        validators=[validate_meaningful_text],
        verbose_name="Nom de l'équipement",
    )
    category = models.CharField(
        max_length=30,
        choices=Category.choices,
        default=Category.VIDEO_PROJECTOR,
        verbose_name="Catégorie",
    )
    brand_model = models.CharField(
        max_length=100,
        validators=[validate_meaningful_text],
        verbose_name="Marque / Modèle",
    )
    storage_location = models.CharField(
        max_length=120,
        validators=[validate_meaningful_text],
        verbose_name="Lieu de retrait et de retour",
    )
    condition_status = models.CharField(
        max_length=20,
        choices=ConditionStatus.choices,
        default=ConditionStatus.GOOD,
        verbose_name="État / Disponibilité",
    )
    assigned_classroom = models.ForeignKey(
        Classroom,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_materials",
        verbose_name="Salle rattachée",
        help_text="Optionnel : associez ce matériel à une salle dédiée, ou laissez vide pour du matériel mobile.",
    )
    specifications = models.TextField(blank=True, verbose_name="Spécifications techniques")
    safety_and_usage_notes = models.TextField(blank=True, verbose_name="Consignes de sécurité et d'utilisation")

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
                    f"Un équipement actif avec le code d'inventaire « {self.inventory_code} » existe déjà."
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
                    "Le matériel de laboratoire et les appareils scientifiques doivent inclure des consignes "
                    "claires de sécurité et de manipulation (au moins 15 caractères)."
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

        if self.assigned_classroom_id:
            assigned_room = Classroom.all_objects.filter(pk=self.assigned_classroom_id).first()
            if assigned_room is None or assigned_room.is_deleted:
                errors["assigned_classroom"] = (
                    "Impossible de rattacher un matériel à une salle archivée ou inexistante."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.inventory_code:
            self.inventory_code = self.inventory_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.inventory_code} — {self.name} ({self.brand_model})"


Material = Gadget
