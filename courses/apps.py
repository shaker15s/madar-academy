"""App configuration for `courses` (catalogue, access control, discussion)."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CoursesConfig(AppConfig):
    """Catalogue, access control and discussion."""
    name = "courses"
    verbose_name = _("Courses")
