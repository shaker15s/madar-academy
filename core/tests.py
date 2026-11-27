"""Site-wide checks: pages render in both languages and every UI string is translated."""

import re
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from core.management.commands.compiletranslations import parse_po

TRANSLATE_TAG = re.compile(r"""{%\s*translate\s+(["'])(.*?)\1""")
BLOCK_TAG = re.compile(r"{%\s*blocktranslate[^%]*%}(.*?){%\s*endblocktranslate", re.S)


# Seeding copies cover images into MEDIA_ROOT; tests use a throwaway folder
# so they never write into the real media/ directory.
TEST_MEDIA = tempfile.mkdtemp(prefix="madar-test-media-")


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class PagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    def test_public_pages_render_in_both_languages(self):
        for lang in ("ar", "en"):
            for path in ("", "courses/", "journal/", "courses/python-from-zero/", "journal/why-rtl-matters-dir-and-logical-css/"):
                with self.subTest(lang=lang, path=path):
                    response = self.client.get(f"/{lang}/{path}")
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, f'lang="{lang}"')

    def test_arabic_is_right_to_left(self):
        self.assertContains(self.client.get("/ar/"), 'dir="rtl"')
        self.assertContains(self.client.get("/en/"), 'dir="ltr"')

    def test_language_switch_keeps_the_same_page(self):
        response = self.client.post("/i18n/setlang/", {"language": "en", "next": "/ar/courses/"})
        self.assertRedirects(response, "/en/courses/", fetch_redirect_response=False)

    def test_dashboard_asks_visitors_to_sign_in(self):
        response = self.client.get("/en/dashboard/")
        self.assertRedirects(response, "/en/accounts/login/?next=/en/dashboard/")

    def test_dashboard_refuses_students_without_a_redirect_loop(self):
        student = get_user_model().objects.create_user("s", "s@example.com", "pass-12345")
        self.client.force_login(student)
        self.assertEqual(self.client.get("/en/dashboard/", follow=True).status_code, 403)

    def test_staff_can_create_a_course_from_the_dashboard(self):
        staff = get_user_model().objects.create_user("t", "t@example.com", "pass-12345", is_staff=True)
        self.client.force_login(staff)
        response = self.client.post(
            "/en/dashboard/courses/new/",
            {
                "title_en": "New", "title_ar": "جديد", "slug": "new-course", "instructor": "Me",
                "level": "beginner", "duration_minutes": 10, "price": "5", "track": "python",
                "video_url": "https://example.com/a.mp4", "is_published": "on",
            },
        )
        self.assertRedirects(response, "/en/dashboard/", fetch_redirect_response=False)
        self.assertContains(self.client.get("/ar/courses/"), "جديد")

    def test_unknown_page_returns_404(self):
        self.assertEqual(self.client.get("/en/nowhere/").status_code, 404)

    def test_cover_view_cannot_escape_the_covers_folder(self):
        # Course videos live next to covers in MEDIA_ROOT; they must never be reachable here.
        for path in ("../course_videos/clip.mp4", "..%2F..%2Fdb.sqlite3", "missing.jpg"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(f"/en/covers/{path}").status_code, 404)


class TranslationCoverageTests(TestCase):
    """Fails if someone adds a UI string to a template without translating it."""

    def test_every_template_string_has_an_arabic_translation(self):
        po = parse_po((settings.BASE_DIR / "locale/ar/LC_MESSAGES/django.po").read_text(encoding="utf-8"))
        missing = set()
        for template in Path(settings.BASE_DIR / "templates").rglob("*.html"):
            text = template.read_text(encoding="utf-8")
            found = {m.group(2) for m in TRANSLATE_TAG.finditer(text)}
            found |= {re.sub(r"{{\s*(\w+)\s*}}", r"%(\1)s", m.group(1)) for m in BLOCK_TAG.finditer(text)}
            missing |= {s for s in found if s not in po}
        self.assertEqual(missing, set(), f"Untranslated strings: {sorted(missing)}")
