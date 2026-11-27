"""
Shared model building blocks.

Content in this academy is written by staff in two languages. Instead of a
heavy translation package we keep one column per language (``title_en``,
``title_ar``) and expose a single attribute (``obj.title``) that follows the
visitor's current language. Simple to query, simple to edit in a form.
"""

from django.db import models
from django.utils.translation import get_language


class TimeStampedModel(models.Model):
    """Adds ``created_at`` / ``updated_at`` to any model."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class BilingualMixin:
    """
    Resolve ``obj.<field>`` to ``obj.<field>_<lang>`` for the active language.

    Subclasses list the translated base names in ``bilingual_fields``.
    If the Arabic text is missing we fall back to English (and vice-versa),
    so a half-translated course never renders an empty title.
    """

    bilingual_fields: tuple[str, ...] = ()
    fallback_order = ("ar", "en")

    def localized(self, field: str) -> str:
        """Return the text for the active language, falling back to the other one if it is blank."""
        active = (get_language() or "ar")[:2]
        for lang in (active, *self.fallback_order):
            value = getattr(self, f"{field}_{lang}", "")
            if value:
                return value
        return ""

    def __getattr__(self, name: str):
        """Make ``obj.title`` resolve through ``localized``; anything else is a normal miss."""
        # Only called when normal attribute lookup fails, so real fields are untouched.
        if name in type(self).bilingual_fields:
            return self.localized(name)
        raise AttributeError(f"{type(self).__name__!s} has no attribute {name!r}")
