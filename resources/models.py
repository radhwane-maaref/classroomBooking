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

    class Status(models.TextChoices):
        OPERATIONAL = "OPERATIONAL", "Opérationnelle"
        MAINTENANCE = "MAINTENANCE", "En maintenance"
        OUT_OF_SERVICE = "OUT_OF_SERVICE", "Hors service"

    CAPACITY_LIMITS = {
        RoomType.LECTURE_ROOM: (15, 160),
        RoomType.AMPHITHEATER: (60, 600),
        RoomType.COMPUTER_LAB: (10, 80),
        RoomType.SCIENCE_LAB: (8, 60),
        RoomType.SEMINAR_ROOM: (6, 50),
    }

    code = models.CharField(max_length=24, validators=[validate_classroom_code], verbose_name="Code salle")
    name = models.CharField(max_length=120, blank=True, default="", verbose_name="Nom de la salle")
    building = models.CharField(max_length=80, blank=True, default="", verbose_name="Bâtiment")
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
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.OPERATIONAL,
        verbose_name="Statut",
    )
    is_operational = models.BooleanField(default=True, verbose_name="Salle opérationnelle")
    description = models.TextField(blank=True, verbose_name="Description")

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=Q(is_deleted=False), name="unique_active_classroom_code"
            ),
            models.UniqueConstraint(
                fields=["name", "building"],
                condition=Q(is_deleted=False) & ~Q(name=""),
                name="unique_active_classroom_name_building",
            ),
        ]

    def __init__(self, *args, **kwargs):
        has_explicit_status = "status" in kwargs
        has_explicit_is_operational = "is_operational" in kwargs
        super().__init__(*args, **kwargs)
        is_from_db_call = len(args) == len(self._meta.concrete_fields) and not kwargs
        if not is_from_db_call:
            self._sync_status_fields(
                force_status_changed=has_explicit_status,
                force_op_changed=has_explicit_is_operational,
                use_loaded_diff=False,
            )
        self._original_status = self.__dict__.get("status")
        self._original_is_operational = self.__dict__.get("is_operational")

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._original_status = instance.__dict__.get("status")
        instance._original_is_operational = instance.__dict__.get("is_operational")
        return instance

    def refresh_from_db(self, using=None, fields=None, from_queryset=None):
        super().refresh_from_db(using=using, fields=fields, from_queryset=from_queryset)
        if "status" in self.__dict__:
            self._original_status = self.__dict__["status"]
        if "is_operational" in self.__dict__:
            self._original_is_operational = self.__dict__["is_operational"]

    def _sync_status_fields(
        self,
        *,
        force_status_changed: bool = False,
        force_op_changed: bool = False,
        use_loaded_diff: bool = True,
    ) -> None:
        if "status" not in self.__dict__ or "is_operational" not in self.__dict__:
            return
        if use_loaded_diff:
            orig_status = getattr(self, "_original_status", self.status)
            orig_op = getattr(self, "_original_is_operational", self.is_operational)
            status_changed = orig_status is not None and self.status != orig_status
            op_changed = orig_op is not None and self.is_operational != orig_op
        else:
            status_changed = force_status_changed
            op_changed = force_op_changed

        if status_changed and not op_changed:
            self.is_operational = self.status == self.Status.OPERATIONAL
        elif op_changed and not status_changed:
            self.status = (
                self.Status.OPERATIONAL if self.is_operational else self.Status.MAINTENANCE
            )
        elif status_changed and op_changed:
            self.is_operational = self.status == self.Status.OPERATIONAL
        else:
            if not self.is_operational and self.status == self.Status.OPERATIONAL:
                self.status = self.Status.MAINTENANCE
            elif self.status != self.Status.OPERATIONAL and self.is_operational:
                self.is_operational = False

    @property
    def is_bookable(self) -> bool:
        return bool(
            not self.is_deleted
            and self.is_operational
            and self.status == self.Status.OPERATIONAL
        )

    def clean(self):
        super().clean()
        self._sync_status_fields()
        errors = {}
        if self.code:
            self.code = self.code.strip().upper()
            if Classroom.objects.filter(code__iexact=self.code).exclude(pk=self.pk).exists():
                errors["code"] = f"Une salle active avec le code « {self.code} » existe déjà."

        self.name = " ".join((self.name or "").strip().split())
        if self.name:
            try:
                validate_meaningful_text(self.name)
            except ValidationError as exc:
                errors["name"] = exc.messages

        self.building = " ".join((self.building or "").strip().split())
        if self.building:
            try:
                validate_meaningful_text(self.building)
            except ValidationError as exc:
                errors["building"] = exc.messages

        if self.name and "name" not in errors:
            building_val = self.building or ""
            if (
                Classroom.objects.filter(name__iexact=self.name, building__iexact=building_val)
                .exclude(pk=self.pk)
                .exists()
            ):
                if building_val:
                    errors["name"] = f"« {self.name} » existe déjà dans « {building_val} »."
                else:
                    errors["name"] = f"Une salle active avec le nom « {self.name} » existe déjà."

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
        if "name" in self.__dict__:
            self.name = " ".join((self.name or "").strip().split())
        if "building" in self.__dict__:
            self.building = " ".join((self.building or "").strip().split())
        self._sync_status_fields()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            fields_set = set(update_fields)
            if "status" in fields_set or "is_operational" in fields_set:
                fields_set.update(["status", "is_operational"])
                kwargs["update_fields"] = list(fields_set)
        super().save(*args, **kwargs)
        if "status" in self.__dict__:
            self._original_status = self.status
        if "is_operational" in self.__dict__:
            self._original_is_operational = self.is_operational

    def __str__(self) -> str:
        label = f"{self.code} — {self.name}" if self.name else self.code
        if self.building:
            return f"{label} ({self.building})"
        return label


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

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Disponible"
        MAINTENANCE = "MAINTENANCE", "En maintenance"
        OUT_OF_SERVICE = "OUT_OF_SERVICE", "Hors service"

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
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.AVAILABLE,
        verbose_name="Statut",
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        is_from_db_call = len(args) == len(self._meta.concrete_fields) and not kwargs
        if not is_from_db_call:
            self._sync_status_fields(is_init=True)
        self._original_status = self.__dict__.get("status")
        self._original_condition_status = self.__dict__.get("condition_status")

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._original_status = instance.__dict__.get("status")
        instance._original_condition_status = instance.__dict__.get("condition_status")
        return instance

    def refresh_from_db(self, using=None, fields=None, from_queryset=None):
        super().refresh_from_db(using=using, fields=fields, from_queryset=from_queryset)
        if "status" in self.__dict__:
            self._original_status = self.__dict__["status"]
        if "condition_status" in self.__dict__:
            self._original_condition_status = self.__dict__["condition_status"]

    def _sync_status_fields(self, *, is_init: bool = False) -> None:
        if "status" not in self.__dict__ or "condition_status" not in self.__dict__:
            return
        if is_init:
            if (
                self.condition_status == self.ConditionStatus.MAINTENANCE
                and self.status == self.Status.AVAILABLE
            ):
                self.status = self.Status.MAINTENANCE
            return

        orig_status = getattr(self, "_original_status", self.status)
        orig_cond = getattr(self, "_original_condition_status", self.condition_status)
        status_changed = orig_status is not None and self.status != orig_status
        condition_changed = orig_cond is not None and self.condition_status != orig_cond

        if (
            status_changed
            and self.status == self.Status.AVAILABLE
            and self.condition_status == self.ConditionStatus.MAINTENANCE
        ):
            self.condition_status = self.ConditionStatus.GOOD
        elif (
            condition_changed
            and self.condition_status == self.ConditionStatus.MAINTENANCE
            and not status_changed
        ):
            self.status = self.Status.MAINTENANCE
        elif (
            self.condition_status == self.ConditionStatus.MAINTENANCE
            and self.status == self.Status.AVAILABLE
        ):
            self.status = self.Status.MAINTENANCE

    @property
    def is_bookable(self) -> bool:
        return bool(
            not self.is_deleted
            and self.status == self.Status.AVAILABLE
            and self.condition_status != self.ConditionStatus.MAINTENANCE
        )

    def clean(self):
        super().clean()
        self._sync_status_fields()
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
        self._sync_status_fields()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            fields_set = set(update_fields)
            if "status" in fields_set or "condition_status" in fields_set:
                fields_set.update(["status", "condition_status"])
                kwargs["update_fields"] = list(fields_set)
        super().save(*args, **kwargs)
        if "status" in self.__dict__:
            self._original_status = self.status
        if "condition_status" in self.__dict__:
            self._original_condition_status = self.condition_status

    def __str__(self) -> str:
        return f"{self.inventory_code} — {self.name} ({self.brand_model})"


Material = Gadget
