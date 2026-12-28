from django.test import TestCase
from django.urls import reverse

from .models import Inquiry, Notice, Program


class PublicPagesTests(TestCase):
    def test_public_pages_load(self):
        for page in ("home", "about", "programs", "admissions", "contact"):
            with self.subTest(page=page):
                response = self.client.get(reverse(page))
                self.assertEqual(response.status_code, 200)

    def test_public_result_pages_do_not_load_bilingual_transliteration(self):
        result_search = self.client.get(reverse("result_search"))
        self.assertNotContains(result_search, "core/urdu-bilingual.js")

    def test_site_header_and_footer_show_madarsa_branding(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, "core/madarsa-logo.png")
        self.assertNotContains(response, "core/madarsa-banner.png")
        self.assertContains(response, 'lang="ur" dir="rtl">جامعۃ البنات نور الاسلام')
        self.assertContains(response, "Jamiatul-Banat Noorul Islam")
        self.assertContains(response, "Islamia Mohalla, Badi Bazar")
        self.assertContains(response, "7079971585")

    def test_homepage_and_programs_page_show_suggested_departments(self):
        home = self.client.get(reverse("home"))
        program_page = self.client.get(reverse("programs"))

        self.assertContains(home, "Courses &amp; departments")
        self.assertContains(home, "Qur&#x27;an Memorization (Hifz)")
        self.assertContains(home, "Calligraphy Arts")
        self.assertNotContains(home, "core/urdu-bilingual.js")
        self.assertContains(program_page, "Advanced Qira&#x27;at")

    def test_home_shows_only_active_programs_and_published_notices(self):
        active = Program.objects.create(name="Quran Studies", description="Study program")
        Program.objects.create(name="Archived", description="Inactive program", is_active=False)
        published = Notice.objects.create(title="Admissions open", body="Apply now")
        Notice.objects.create(title="Draft", body="Not public", is_published=False)

        response = self.client.get(reverse("home"))

        self.assertContains(response, active.name)
        self.assertContains(response, published.title)
        self.assertNotContains(response, "Archived")
        self.assertNotContains(response, "Draft")

    def test_contact_form_saves_valid_inquiry_and_redirects(self):
        response = self.client.post(
            reverse("contact"),
            {
                "name": "Amina",
                "email": "amina@example.com",
                "phone": "",
                "message": "Please share admission details.",
            },
        )

        self.assertRedirects(response, reverse("contact"))
        self.assertEqual(Inquiry.objects.count(), 1)
        self.assertEqual(Inquiry.objects.get().name, "Amina")

    def test_contact_form_rejects_invalid_email(self):
        response = self.client.post(
            reverse("contact"),
            {
                "name": "Amina",
                "email": "not-an-email",
                "phone": "",
                "message": "Please share admission details.",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)
        self.assertContains(response, "Enter a valid email address.")

    def test_contact_form_reports_required_fields_for_empty_submission(self):
        response = self.client.post(reverse("contact"), {})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)
        self.assertContains(response, "This field is required.")
