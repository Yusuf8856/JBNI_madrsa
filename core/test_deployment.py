import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase


class RenderAdminBootstrapTests(TestCase):
    def test_creates_admin_once_without_resetting_existing_password(self):
        with patch.dict(
            os.environ,
            {
                "DJANGO_BOOTSTRAP_ADMIN_USERNAME": "schooladmin",
                "DJANGO_BOOTSTRAP_ADMIN_PASSWORD": "initial-safe-test-password",
            },
        ):
            call_command("bootstrap_render_admin")

        admin = get_user_model().objects.get(username="schooladmin")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password("initial-safe-test-password"))

        with patch.dict(
            os.environ,
            {
                "DJANGO_BOOTSTRAP_ADMIN_USERNAME": "schooladmin",
                "DJANGO_BOOTSTRAP_ADMIN_PASSWORD": "different-test-password",
            },
        ):
            call_command("bootstrap_render_admin")

        admin.refresh_from_db()
        self.assertTrue(admin.check_password("initial-safe-test-password"))
        self.assertFalse(admin.check_password("different-test-password"))

    def test_skips_when_bootstrap_credentials_are_not_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            call_command("bootstrap_render_admin")

        self.assertFalse(get_user_model().objects.filter(username="schooladmin").exists())

    def test_rejects_an_existing_non_superuser_with_the_configured_name(self):
        get_user_model().objects.create_user(username="schooladmin", password="ordinary-user-password")

        with patch.dict(
            os.environ,
            {
                "DJANGO_BOOTSTRAP_ADMIN_USERNAME": "schooladmin",
                "DJANGO_BOOTSTRAP_ADMIN_PASSWORD": "new-superuser-password",
            },
        ):
            with self.assertRaises(CommandError):
                call_command("bootstrap_render_admin")

        self.assertFalse(get_user_model().objects.get(username="schooladmin").is_superuser)

    def test_rejects_incomplete_bootstrap_credentials(self):
        with patch.dict(os.environ, {"DJANGO_BOOTSTRAP_ADMIN_USERNAME": "schooladmin"}, clear=True):
            with self.assertRaises(CommandError):
                call_command("bootstrap_render_admin")

        self.assertFalse(get_user_model().objects.filter(username="schooladmin").exists())
