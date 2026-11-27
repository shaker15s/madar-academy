"""The academy journal — a separate app so it can grow (tags, RSS) on its own."""

import math

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BilingualMixin, TimeStampedModel

WORDS_PER_MINUTE = 200


class PostQuerySet(models.QuerySet):
    """Chainable filters for journal posts."""

    def published(self):
        """Only posts that are switched on and whose publish date has arrived."""
        return self.filter(is_published=True, published_at__lte=timezone.now())


class Post(BilingualMixin, TimeStampedModel):
    """A bilingual journal article; scheduled posts stay hidden until ``published_at``."""

    bilingual_fields = ("title", "excerpt", "body")

    title_en = models.CharField(_("title (English)"), max_length=160)
    title_ar = models.CharField(_("title (Arabic)"), max_length=160)
    excerpt_en = models.CharField(_("excerpt (English)"), max_length=280, blank=True)
    excerpt_ar = models.CharField(_("excerpt (Arabic)"), max_length=280, blank=True)
    body_en = models.TextField(_("body (English)"), help_text=_("Blank lines separate paragraphs."))
    body_ar = models.TextField(_("body (Arabic)"), help_text=_("Blank lines separate paragraphs."))

    slug = models.SlugField(unique=True)
    cover = models.FileField(
        _("cover image"),
        upload_to="covers/",
        blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])],
    )
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    published_at = models.DateTimeField(_("publish date"), default=timezone.now)
    is_published = models.BooleanField(_("published"), default=True)

    objects = PostQuerySet.as_manager()

    class Meta:
        ordering = ["-published_at"]
        verbose_name = _("post")
        verbose_name_plural = _("posts")

    def __str__(self):
        return self.title_en

    def get_absolute_url(self):
        """Public address of this post (language-prefixed by Django)."""
        return reverse("blog:detail", args=[self.slug])

    @property
    def cover_url(self) -> str:
        """Uploaded cover, or '' so templates can simply skip the picture."""
        if not self.cover:
            return ""
        return reverse("core:cover", args=[self.cover.name.removeprefix("covers/")])

    @property
    def reading_minutes(self) -> int:
        """Estimated reading time (at least one minute) from the active language's body."""
        return max(1, math.ceil(len(self.body.split()) / WORDS_PER_MINUTE))
