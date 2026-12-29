import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the initial Render test administrator from environment variables."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_BOOTSTRAP_ADMIN_USERNAME", "").strip()
        password = os.environ.get("DJANGO_BOOTSTRAP_ADMIN_PASSWORD", "")
        if not username and not password:
            self.stdout.write("Render administrator bootstrap skipped; no credentials configured.")
            return
        if not username:
            raise CommandError("DJANGO_BOOTSTRAP_ADMIN_USERNAME is required.")

        User = get_user_model()
        existing_user = User.objects.filter(username=username).first()
        if existing_user:
            if not existing_user.is_superuser:
                raise CommandError(f"The configured username {username!r} belongs to a non-superuser.")
            self.stdout.write("The configured Render administrator already exists; leaving it unchanged.")
            return
        if not password:
            raise CommandError("DJANGO_BOOTSTRAP_ADMIN_PASSWORD is required to create the administrator.")

        User.objects.create_superuser(username=username, email="", password=password)
        self.stdout.write("Created the initial Render administrator.")
