import re

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


def validate_person_or_dept_name(value: str) -> None:
    cleaned = (value or "").strip()
    if len(cleaned) < 2:
        raise ValidationError("Doit contenir au moins 2 caractères.")
    if not re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}", cleaned):
        raise ValidationError("Doit contenir des lettres alphabétiques valides.")
    if re.fullmatch(r"(.)\1{3,}", cleaned.lower()):
        raise ValidationError("Les caractères répétitifs factices ne sont pas autorisés.")


class User(AbstractUser):
    """
    Custom University User supporting two explicit roles:
    - PROFESSOR: Can browse classrooms & gadgets, check availability, and create/cancel own bookings.
    - ADMIN: University Administration; can manage classrooms, gadgets, users, and oversee all bookings.
    """

    class Role(models.TextChoices):
        PROFESSOR = "PROFESSOR", "Professeur"
        ADMIN = "ADMIN", "Administration universitaire"

    email = models.EmailField(
        unique=True,
        help_text="Adresse e-mail institutionnelle (doit être unique).",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PROFESSOR,
        db_index=True,
        verbose_name="Rôle",
    )
    department = models.CharField(
        max_length=100,
        default="Faculté générale",
        validators=[validate_person_or_dept_name],
        verbose_name="Département",
        help_text="Département académique ou service administratif.",
    )

    class Meta:
        ordering = ["last_name", "first_name", "username"]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.is_superuser and self.role != self.Role.ADMIN:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_university_admin(self) -> bool:
        return bool(self.is_active and (self.role == self.Role.ADMIN or self.is_superuser))

    @property
    def is_professor(self) -> bool:
        return bool(self.is_active and self.role == self.Role.PROFESSOR)

    @property
    def display_name(self) -> str:
        full = self.get_full_name().strip()
        if full:
            prefix = "Pr. " if self.role == self.Role.PROFESSOR else ""
            return f"{prefix}{full}"
        return self.username

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_role_display()})"
