"""Staff dashboard forms: styled ModelForms for creating and editing courses and posts."""

from django import forms

from blog.models import Post
from courses.models import Course


class StyledModelForm(forms.ModelForm):
    """Adds the design-system class and the right writing direction to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if not isinstance(widget, (forms.CheckboxInput, forms.FileInput)):
                widget.attrs.setdefault("class", "field")
            # Arabic inputs type right-to-left even inside the English dashboard.
            if name.endswith("_ar"):
                widget.attrs.update(dir="rtl", lang="ar")
            elif name.endswith("_en"):
                widget.attrs.update(dir="ltr", lang="en")


class CourseForm(StyledModelForm):
    """Create/edit a course (both languages, price, cover and video)."""

    class Meta:
        model = Course
        fields = [
            "title_en", "title_ar", "slug",
            "tagline_en", "tagline_ar",
            "description_en", "description_ar",
            "outline_en", "outline_ar",
            "instructor", "level", "duration_minutes", "price",
            "track", "cover",
            "video_file", "video_url",
            "is_published",
        ]
        widgets = {
            "description_en": forms.Textarea(attrs={"rows": 5}),
            "description_ar": forms.Textarea(attrs={"rows": 5}),
            "outline_en": forms.Textarea(attrs={"rows": 5}),
            "outline_ar": forms.Textarea(attrs={"rows": 5}),
        }


class PostForm(StyledModelForm):
    """Create/edit a journal post (both languages, cover, publish date)."""

    class Meta:
        model = Post
        fields = [
            "title_en", "title_ar", "slug",
            "excerpt_en", "excerpt_ar",
            "body_en", "body_ar",
            "cover", "published_at", "is_published",
        ]
        widgets = {
            "body_en": forms.Textarea(attrs={"rows": 12}),
            "body_ar": forms.Textarea(attrs={"rows": 12}),
            "published_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }
