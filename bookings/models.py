from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from resources.validators import validate_meaningful_text


class Booking(models.Model):
    class ResourceType(models.TextChoices):
        CLASSROOM = "CLASSROOM", "Salle"
        GADGET = "GADGET", "Équipement universitaire"

    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "Confirmée"
        CANCELLED = "CANCELLED", "Annulée"

    professor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    resource_type = models.CharField(max_length=20, choices=ResourceType.choices)
    classroom = models.ForeignKey(
        "resources.Classroom", null=True, blank=True, on_delete=models.PROTECT, related_name="bookings"
    )
    gadget = models.ForeignKey(
        "resources.Gadget", null=True, blank=True, on_delete=models.PROTECT, related_name="bookings"
    )
    booking_date = models.DateField(db_index=True)
    start_time = models.DateTimeField(db_index=True)
    end_time = models.DateTimeField(db_index=True)
    purpose = models.CharField(max_length=200, validators=[validate_meaningful_text])
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.CONFIRMED, db_index=True
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    cancellation_reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(classroom__isnull=False, gadget__isnull=True, resource_type="CLASSROOM")
                    | Q(classroom__isnull=True, gadget__isnull=False, resource_type="GADGET")
                ),
                name="booking_exact_single_resource",
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="booking_end_after_start",
            ),
        ]

    @property
    def target_resource(self):
        return self.classroom if self.resource_type == self.ResourceType.CLASSROOM else self.gadget

    @property
    def is_cancellable(self) -> bool:
        return self.status == self.Status.CONFIRMED and self.end_time > timezone.now()

    def cancel(self, user=None, reason: str = "") -> None:
        self.status = self.Status.CANCELLED
        self.cancelled_at = timezone.now()
        if user is not None and getattr(user, "pk", None):
            self.cancelled_by = user
        self.cancellation_reason = (reason or "")[:200]
        self.save(update_fields=["status", "cancelled_at", "cancelled_by", "cancellation_reason"])

    def clean(self):
        super().clean()
        errors = {}
        has_room = self.classroom_id is not None
        has_gadget = self.gadget_id is not None
        if has_room == has_gadget:
            raise ValidationError("Sélectionnez soit une seule salle, soit un seul équipement universitaire.")

        if has_room:
            self.resource_type = self.ResourceType.CLASSROOM
            if self.classroom.is_deleted or not self.classroom.is_operational:
                errors["classroom"] = "Cette salle est indisponible ou fermée pour maintenance."
        else:
            self.resource_type = self.ResourceType.GADGET
            if self.gadget.is_deleted or not self.gadget.is_bookable:
                errors["gadget"] = "Cet équipement est archivé ou en maintenance."

        if self.start_time and self.end_time:
            ls = timezone.localtime(self.start_time)
            le = timezone.localtime(self.end_time)
            self.booking_date = ls.date()
            if ls.date() != le.date():
                errors["end_time"] = "Les heures de début et de fin doivent être sur la même journée."
            elif self.end_time <= self.start_time:
                errors["end_time"] = "L'heure de fin doit être strictement postérieure à l'heure de début."
            else:
                dur = self.end_time - self.start_time
                if dur < timedelta(minutes=30):
                    errors["end_time"] = "La durée minimale d'une réservation est de 30 minutes."
                elif dur > timedelta(hours=6):
                    errors["end_time"] = "La durée maximale d'une réservation est de 6 heures."
                oh = getattr(settings, "UNIVERSITY_OPEN_HOUR", 8)
                ch = getattr(settings, "UNIVERSITY_CLOSE_HOUR", 20)
                if ls.hour < oh or le.hour > ch or (le.hour == ch and le.minute > 0):
                    errors["start_time"] = (
                        f"Les réservations doivent être comprises dans les horaires d'ouverture ({oh:02d}:00–{ch:02d}:00)."
                    )
                if self.pk is None and self.status == self.Status.CONFIRMED and self.start_time < timezone.now():
                    errors["start_time"] = "Impossible de créer une réservation dans le passé."

        if not errors and self.status == self.Status.CONFIRMED and self.start_time and self.end_time:
            qs = Booking.objects.filter(
                status=Booking.Status.CONFIRMED,
                start_time__lt=self.end_time,
                end_time__gt=self.start_time,
            ).exclude(pk=self.pk)
            qs = qs.filter(classroom_id=self.classroom_id) if has_room else qs.filter(gadget_id=self.gadget_id)
            conflict = qs.select_related("professor").first()
            if conflict:
                cs = timezone.localtime(conflict.start_time).strftime("%H:%M")
                ce = timezone.localtime(conflict.end_time).strftime("%H:%M")
                raise ValidationError(
                    f"Déjà réservé de {cs} à {ce} par {conflict.professor.display_name}."
                )
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return f"{self.target_resource} | {self.booking_date} ({self.professor.display_name})"
