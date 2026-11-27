"""Django admin registration for journal posts."""

from django.contrib import admin

from .models import Post


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    """Journal posts with a slug that fills itself from the English title."""
    list_display = ("title_en", "title_ar", "is_published", "published_at")
    list_filter = ("is_published",)
    search_fields = ("title_en", "title_ar")
    prepopulated_fields = {"slug": ("title_en",)}
