"""Django admin registrations for courses, enrollments and comments (power-user view)."""

from django.contrib import admin

from .models import Comment, Course, Enrollment


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    """Course list with search and a slug that fills itself from the English title."""
    list_display = ("title_en", "title_ar", "price", "level", "is_published", "created_at")
    list_filter = ("is_published", "level")
    search_fields = ("title_en", "title_ar", "instructor")
    prepopulated_fields = {"slug": ("title_en",)}


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    """Who owns which course (staff can grant or revoke access here)."""
    list_display = ("user", "course", "created_at")
    list_filter = ("course",)
    search_fields = ("user__username", "user__email")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Moderate discussion comments and replies."""
    list_display = ("author", "course", "parent", "created_at")
    list_filter = ("course",)
    search_fields = ("body",)
