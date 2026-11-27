"""
Courses, who owns them, and the conversation under each video.

Access rule (the heart of the product):
    A course page is public, but its video and its comments are visible
    only to (a) staff and (b) users holding an ``Enrollment`` for it.
    Enrollments are created exclusively by ``payments.services.fulfill_order``
    after Stripe confirms the payment, or instantly for free courses.
"""

from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.models import BilingualMixin, TimeStampedModel

# Bundled cover photos per track (credits in static/CREDITS.md).
TRACK_COVERS = {
    "python": "python.jpg",
    "web": "web-development.jpg",
    "data": "data-ai.jpg",
    "mobile": "mobile-apps.jpg",
    "git": "git-command-line.jpg",
    "uiux": "ui-ux-design.jpg",
}


class CourseQuerySet(models.QuerySet):
    """Chainable filters shared by every view that lists courses."""

    def published(self):
        """Courses switched on for the public catalogue."""
        return self.filter(is_published=True)

    def free(self):
        """Courses priced at zero (granted instantly, no Stripe)."""
        return self.filter(price=0)

    def with_ownership(self, user) -> list["Course"]:
        """Evaluate the queryset, tagging each course with ``.owned`` for its lock badge."""
        owned_ids = set()
        if user.is_authenticated:
            owned_ids = set(user.enrollments.values_list("course_id", flat=True))
        courses = list(self)
        for course in courses:
            course.owned = user.is_authenticated and (user.is_staff or course.id in owned_ids)
        return courses


class Course(BilingualMixin, TimeStampedModel):
    """A sellable course: bilingual copy, catalogue facts, and its single video."""

    class Level(models.TextChoices):
        BEGINNER = "beginner", _("Beginner")
        INTERMEDIATE = "intermediate", _("Intermediate")
        ADVANCED = "advanced", _("Advanced")

    class Track(models.TextChoices):
        """The subject area. It also picks a default cover photo when none is uploaded."""

        PYTHON = "python", _("Python")
        WEB = "web", _("Web")
        DATA = "data", _("Data")
        MOBILE = "mobile", _("Mobile")
        GIT = "git", _("Git & terminal")
        UIUX = "uiux", _("UI/UX")

    bilingual_fields = ("title", "tagline", "description", "outline")

    # --- Bilingual content -------------------------------------------------
    title_en = models.CharField(_("title (English)"), max_length=140)
    title_ar = models.CharField(_("title (Arabic)"), max_length=140)
    tagline_en = models.CharField(_("tagline (English)"), max_length=220, blank=True)
    tagline_ar = models.CharField(_("tagline (Arabic)"), max_length=220, blank=True)
    description_en = models.TextField(_("description (English)"), blank=True)
    description_ar = models.TextField(_("description (Arabic)"), blank=True)
    outline_en = models.TextField(_("lessons (English)"), blank=True, help_text=_("One lesson per line."))
    outline_ar = models.TextField(_("lessons (Arabic)"), blank=True, help_text=_("One lesson per line."))

    # --- Catalogue facts ---------------------------------------------------
    slug = models.SlugField(
        _("web address"), unique=True, help_text=_("Used in the address, e.g. intro-to-python")
    )
    instructor = models.CharField(_("instructor"), max_length=120)
    level = models.CharField(_("level"), max_length=20, choices=Level, default=Level.BEGINNER)
    duration_minutes = models.PositiveIntegerField(_("duration (minutes)"), default=30)
    price = models.DecimalField(
        _("price (USD)"),
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_("Set 0 for a free course."),
    )
    track = models.CharField(_("track"), max_length=12, choices=Track, default=Track.PYTHON)
    cover = models.FileField(
        _("cover image"),
        upload_to="covers/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
        help_text=_("Optional. Without one, the track's photo is used."),
    )

    # --- The one video (spec: a single video per course, for the trial) ----
    video_file = models.FileField(
        _("video file"),
        upload_to="course_videos/",
        blank=True,
        validators=[FileExtensionValidator(["mp4", "webm"])],
        help_text=_("Upload an MP4/WebM. It is streamed only to enrolled students."),
    )
    video_url = models.URLField(
        _("video link"),
        blank=True,
        help_text=_("Or paste a direct .mp4 link or a YouTube/Vimeo link."),
    )

    is_published = models.BooleanField(_("published"), default=True)

    objects = CourseQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("course")
        verbose_name_plural = _("courses")

    def __str__(self):
        return self.title_en

    def get_absolute_url(self):
        """Public address of this course page (language-prefixed by Django)."""
        return reverse("courses:detail", args=[self.slug])

    def clean(self):
        """Cross-field rules: a video source is required and the price must be chargeable."""
        if not self.video_file and not self.video_url:
            raise ValidationError(_("Add a video file or a video link."))
        # Stripe refuses charges below its minimum, so a price is either 0 (free) or at least that.
        if self.price is not None and 0 < self.price < Decimal(str(settings.STRIPE_MIN_AMOUNT)):
            raise ValidationError({"price": _("Use 0 for a free course, or at least $0.50.")})

    # --- Access ------------------------------------------------------------
    @property
    def is_free(self) -> bool:
        """Free courses skip Stripe and enroll the student immediately."""
        return self.price == 0

    def is_unlocked_for(self, user) -> bool:
        """True if this user may watch the video and join the discussion."""
        if not user.is_authenticated:
            return False
        if user.is_staff:
            return True
        return self.enrollments.filter(user=user).exists()

    # --- Display helpers -----------------------------------------------------
    @property
    def cover_url(self) -> str:
        """Uploaded cover if there is one, otherwise the track's bundled photo."""
        if self.cover:
            return reverse("core:cover", args=[self.cover.name.removeprefix("covers/")])
        return static(f"img/courses/{TRACK_COVERS[self.track]}")

    @property
    def lessons(self) -> list[str]:
        """The outline as a list, one lesson per non-empty line."""
        return [line.strip() for line in self.outline.splitlines() if line.strip()]

    # --- Video helpers used by the player template --------------------------
    @property
    def embed_url(self) -> str:
        """Return an iframe URL for YouTube/Vimeo links, or '' for direct files."""
        if not self.video_url:
            return ""
        parsed = urlparse(self.video_url)
        host = parsed.netloc.lower().removeprefix("www.")
        if host in {"youtube.com", "m.youtube.com"}:
            video_id = parse_qs(parsed.query).get("v", [""])[0]
            return f"https://www.youtube-nocookie.com/embed/{video_id}" if video_id else ""
        if host == "youtu.be":
            return f"https://www.youtube-nocookie.com/embed/{parsed.path.lstrip('/')}"
        if host == "vimeo.com":
            return f"https://player.vimeo.com/video/{parsed.path.lstrip('/')}"
        return ""


class Enrollment(TimeStampedModel):
    """Proof that a user owns a course. One row per (user, course)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrollments")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="enrollments")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "course"], name="unique_enrollment")]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} → {self.course}"


class Comment(TimeStampedModel):
    """
    A comment under the course video. ``parent`` turns it into a reply.

    Threads are kept one level deep (comment → replies), which is how
    people actually talk under a lesson and keeps the UI readable on phones.
    """

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies"
    )
    body = models.TextField(_("comment"), max_length=2000)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["course", "parent", "created_at"])]

    def __str__(self):
        return f"{self.author}: {self.body[:40]}"

    def clean(self):
        """A reply must live in its parent's course, and replies are one level deep only."""
        if self.parent_id:
            if self.parent.course_id != self.course_id:
                raise ValidationError(_("A reply must belong to the same course."))
            if self.parent.parent_id:
                raise ValidationError(_("Replies cannot be nested further."))
