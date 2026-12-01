import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        "Idempotently creates the initial University Administration account "
        "from environment variables if configured."
    )

    def handle(self, *args, **options):
        username = os.environ.get("INITIAL_ADMIN_USERNAME", "").strip()
        email = os.environ.get("INITIAL_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("INITIAL_ADMIN_PASSWORD", "").strip()

        if not (username and email and password):
            self.stdout.write(
                "INITIAL_ADMIN_* environment variables not set; skipping bootstrap."
            )
            return

        User = get_user_model()
        if User.objects.filter(username=username).exists() or User.objects.filter(email=email).exists():
            self.stdout.write(f"Initial admin '{username}' already exists; skipping.")
            return

        User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
            first_name="University",
            last_name="Administrator",
            role=User.Role.ADMIN,
            department="University Administration",
        )
        self.stdout.write(self.style.SUCCESS(f"Created initial University Admin '{username}'."))
