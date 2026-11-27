"""Site-wide views: the landing page, public cover images and the branded 404."""

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404
from django.shortcuts import render
from django.utils._os import safe_join
from django.views.decorators.cache import cache_control

from blog.models import Post
from courses.models import Course

# Tracks that get a tab in the home page's live editor.
EDITOR_TRACKS = ("python", "web", "data")


def home(request):
    """Landing page: the admission pass, the course passes, the live editor, the journal."""
    published = Course.objects.published()
    context = {
        "courses": published.with_ownership(request.user),
        "free_course": published.free().first(),
        # The course each editor tab links to (first published course of that track).
        "track_courses": {track: published.filter(track=track).first() for track in EDITOR_TRACKS},
        "posts": Post.objects.published()[:6],
        "post_count": Post.objects.published().count(),
    }
    return render(request, "core/home.html", context)


@cache_control(public=True, max_age=60 * 60 * 24)
def cover(request, name):
    """
    Serve an uploaded cover image (public by nature, so browsers may cache it for a day).

    Only the media/covers/ folder is reachable here; course videos live in a
    different folder and are streamed by courses.views.stream_video after an
    access check. safe_join blocks "../" tricks.
    """
    try:
        path = safe_join(settings.MEDIA_ROOT, "covers", name)
        return FileResponse(open(path, "rb"))
    except (OSError, SuspiciousFileOperation):  # missing file, or a path outside covers/
        raise Http404 from None


def not_found(request, exception):
    """Branded 404 page, registered as `handler404` in config/urls.py."""
    return render(request, "core/404.html", status=404)
