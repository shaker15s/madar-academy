"""
Fill the database with the demo catalogue from core/fixtures/demo_content.json.

* Create-only: a course or article that already exists (matched by slug) is
  left untouched, so edits made in the dashboard survive every deploy
  (build.sh runs this command on each one).
* Content (courses + articles, Arabic and English) lives in the JSON file, not
  in this script, so editors can change copy without touching Python.
* Creates the demo admin account (admin / admin123) so reviewers can open the
  dashboard straight away. This is a graduation demo with fake data, so the
  password is deliberately simple and public (it is listed in the README).
  Override with DJANGO_ADMIN_USERNAME / DJANGO_ADMIN_PASSWORD for anything real.
"""

import json
import os
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand
from django.utils import timezone

from blog.models import Post
from courses.models import Course

CONTENT_FILE = Path(__file__).resolve().parents[2] / "fixtures" / "demo_content.json"

# Demo-only credentials, listed in the README so reviewers can sign in.
DEMO_ADMIN_USERNAME = "admin"
DEMO_ADMIN_PASSWORD = "admin123"

# A short CC0 clip hosted by MDN — reliable and licence-free for the trial video.
DEMO_VIDEO = "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4"

# Bundled photographs used as article covers (credits in static/CREDITS.md).
POST_COVERS = {
    "how-to-read-a-python-traceback": "img/photos/laptop-code-desk.jpg",
    "git-commit-habits-that-save-you": "img/photos/typing-hands-dark.jpg",
    "css-grid-vs-flexbox-one-page": "img/photos/code-laptop-workspace.jpg",
    "30-day-learning-plan-for-busy-beginners": "img/photos/man-night-study.jpg",
    "why-rtl-matters-dir-and-logical-css": "img/photos/cairo-nile-towers.jpg",
}


class Command(BaseCommand):
    """Management command: `python manage.py seed_demo`."""
    help = "Create any missing demo courses, articles and the demo admin account."

    def handle(self, *args, **options):
        """Seed courses and posts from the JSON fixture, then make sure the demo admin exists."""
        content = json.loads(CONTENT_FILE.read_text(encoding="utf-8"))
        for data in content["courses"]:
            self._upsert_course(data)
        for data in content["posts"]:
            self._upsert_post(data)
        self._ensure_admin()
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {len(content['courses'])} courses and {len(content['posts'])} posts."
        ))

    def _upsert_course(self, data):
        Course.objects.get_or_create(
            slug=data["slug"],
            defaults={
                "title_en": data["title_en"], "title_ar": data["title_ar"],
                "tagline_en": data["tagline_en"], "tagline_ar": data["tagline_ar"],
                "description_en": data["description_en"], "description_ar": data["description_ar"],
                "outline_en": "\n".join(data["outline_en"]), "outline_ar": "\n".join(data["outline_ar"]),
                "instructor": data["instructor"],
                "level": data["level"],
                "duration_minutes": data["duration_minutes"],
                "price": Decimal(str(data["price"])),
                "track": data["cover_hint"],
                "video_url": DEMO_VIDEO,
            },
        )

    def _upsert_post(self, data):
        post, _ = Post.objects.get_or_create(
            slug=data["slug"],
            defaults={
                "title_en": data["title_en"], "title_ar": data["title_ar"],
                "excerpt_en": data["excerpt_en"], "excerpt_ar": data["excerpt_ar"],
                "body_en": data["body_en"], "body_ar": data["body_ar"],
                "published_at": timezone.now() - timedelta(days=data["days_ago"]),
            },
        )
        # Attach the bundled cover once (copied into media/covers/).
        source = settings.BASE_DIR / "static" / POST_COVERS.get(post.slug, "")
        if not post.cover and source.is_file():
            with source.open("rb") as fh:
                post.cover.save(f"{post.slug}{source.suffix}", File(fh), save=True)

    def _ensure_admin(self):
        """Create the demo admin once; an existing account is never modified."""
        username = os.environ.get("DJANGO_ADMIN_USERNAME", DEMO_ADMIN_USERNAME)
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", DEMO_ADMIN_PASSWORD)
        user, created = get_user_model().objects.get_or_create(
            username=username,
            defaults={"is_staff": True, "is_superuser": True, "email": f"{username}@example.com"},
        )
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created admin '{username}'"))
