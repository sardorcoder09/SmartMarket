import os
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    """Loyiha serverda apyti avtomatik superuser yaratadi"""
    help = "Create default superuser from environment variables if it does not exist"

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "").strip()
        full_name = os.environ.get("DJANGO_SUPERUSER_FULL_NAME", "Admin").strip()

        if not username or not password:
            self.stdout.write(
                self.style.WARNING(
                    "DJANGO_SUPERUSER_USERNAME or DJANGO_SUPERUSER_PASSWORD not set. Skipping default admin creation."
                )
            )
            return

        User = get_user_model()
        if User.objects.filter(username=username).exists():
            self.stdout.write(
                self.style.SUCCESS(f"Superuser '{username}' already exists. Skipping.")
            )
            return

        extra_fields = {
            "is_staff": True,
            "is_superuser": True,
            "is_active": True,
        }

        field_names = {f.name for f in User._meta.get_fields() if hasattr(f, "name")}
        if "full_name" in field_names and full_name:
            extra_fields["full_name"] = full_name

        # Agar custom User modelda `role` maydoni bo'lsa, mos qiymatni qo'shamiz
        if "role" in field_names:
            role_field = User._meta.get_field("role")
            choices = [c[0] for c in (role_field.choices or [])]
            if "owner" in choices:
                extra_fields["role"] = "owner"
            elif "admin" in choices:
                extra_fields["role"] = "admin"

        User.objects.create_superuser(username=username, password=password, **extra_fields)
        self.stdout.write(
            self.style.SUCCESS(f"Superuser '{username}' created successfully.")
        )