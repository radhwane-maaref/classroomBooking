import re

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


def validate_person_or_dept_name(value: str) -> None:
    cleaned = (value or "").strip()
    if len(cleaned) < 2:
        raise ValidationError("Must contain at least 2 characters.")
    if not re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}", cleaned):
        raise ValidationError("Must contain meaningful alphabetical letters.")
    if re.fullmatch(r"(.)\1{3,}", cleaned.lower()):
        raise ValidationError("Repeated placeholder characters are not allowed.")


class User(AbstractUser):
    """
    Custom University User supporting two explicit roles:
    - PROFESSOR: Can browse classrooms & gadgets, check availability, and create/cancel own bookings.
    - ADMIN: University Administration; can manage classrooms, gadgets, users, and oversee all bookings.
    """

    class Role(models.TextChoices):
        PROFESSOR = "PROFESSOR", "Professor"
        ADMIN = "ADMIN", "University Administration"

    email = models.EmailField(
        unique=True,
        help_text="Institutional email address (must be unique).",
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PROFESSOR,
        db_index=True,
    )
    department = models.CharField(
        max_length=100,
        default="General Faculty",
        validators=[validate_person_or_dept_name],
        help_text="Academic department or administrative unit.",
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
            prefix = "Prof. " if self.role == self.Role.PROFESSOR else ""
            return f"{prefix}{full}"
        return self.username

    def __str__(self) -> str:
        return f"{self.display_name} ({self.get_role_display()})"

