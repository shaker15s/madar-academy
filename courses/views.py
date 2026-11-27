"""
Course pages.

Security notes for reviewers:
* The detail page is public (it sells the course), but the player and the
  discussion are only rendered when ``course.is_unlocked_for(user)``.
* Uploaded video files are never exposed under /media/. ``stream_video``
  re-checks access on every request and supports HTTP Range so the browser
  can seek inside the video.
* Comment endpoints re-check access too: hiding a form is not a permission.
"""

import mimetypes
import re
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import CommentForm
from .models import Comment, Course

# A small guard against accidental double-posting / flooding.
COMMENT_COOLDOWN = timedelta(seconds=8)
# Matches a single HTTP byte range: "bytes=0-99", "bytes=100-" or the suffix form "bytes=-500".
RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")
# Upper bound for one partial response, so a "bytes=0-" request can't read a whole file into memory.
MAX_RANGE_BYTES = 4 * 1024 * 1024


def course_list(request):
    """The public catalogue; each card shows whether the visitor already owns the course."""
    courses = Course.objects.published().with_ownership(request.user)
    return render(request, "courses/list.html", {"courses": courses})


def course_detail(request, slug):
    """Public sales page; the player and discussion are included only for unlocked users."""
    course = get_object_or_404(Course.objects.published(), slug=slug)
    unlocked = course.is_unlocked_for(request.user)

    comments = []
    if unlocked:
        # Top-level comments with their replies in two queries, oldest thread first.
        replies = Comment.objects.select_related("author")
        comments = (
            course.comments.filter(parent__isnull=True)
            .select_related("author")
            .prefetch_related(Prefetch("replies", queryset=replies))
        )

    context = {
        "course": course,
        "unlocked": unlocked,
        "comments": comments,
        "comment_count": course.comments.count() if unlocked else 0,
        "form": CommentForm(),
        # Shows the "just unlocked" moment once, right after a successful payment.
        "just_unlocked": request.session.pop("just_unlocked", None) == course.slug,
        "student_count": course.enrollments.count(),
    }
    return render(request, "courses/detail.html", context)


@login_required
def stream_video(request, slug):
    """
    Serve an uploaded video to authorised users, honouring Range requests.

    Range support (206 Partial Content) is what lets the browser seek and start
    playing before the whole file has downloaded.
    """
    course = get_object_or_404(Course, slug=slug)
    if not course.is_unlocked_for(request.user):
        return HttpResponseForbidden()
    if not course.video_file:
        raise Http404

    file = course.video_file
    size = file.size
    content_type = mimetypes.guess_type(file.name)[0] or "video/mp4"
    match = RANGE_RE.match(request.headers.get("Range", ""))

    if not match:
        response = FileResponse(file.open("rb"), content_type=content_type)
        response["Accept-Ranges"] = "bytes"
        response["Cache-Control"] = "private, no-store"  # paid content: never in shared caches
        return response

    # Partial content: "bytes=start-end" (either side may be empty).
    start_s, end_s = match.groups()
    if start_s:
        start = int(start_s)
        end = min(int(end_s), size - 1) if end_s else size - 1
    else:  # suffix range: last N bytes
        start, end = max(size - int(end_s or 0), 0), size - 1
    if start > end or start >= size:
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response

    with file.open("rb") as fh:
        fh.seek(start)
        chunk = fh.read(min(end - start + 1, MAX_RANGE_BYTES))
    response = HttpResponse(chunk, status=206, content_type=content_type)
    response["Content-Range"] = f"bytes {start}-{start + len(chunk) - 1}/{size}"
    response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
@require_POST
def add_comment(request, slug):
    """Post a comment or reply (unlocked users only), with a short cooldown against flooding."""
    course = get_object_or_404(Course.objects.published(), slug=slug)
    if not course.is_unlocked_for(request.user):
        return HttpResponseForbidden()

    form = CommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, " ".join(form.errors.get("body", [_("Invalid comment.")])))
        return redirect(f"{course.get_absolute_url()}#discussion")

    last = request.user.comments.order_by("-created_at").first()
    if last and timezone.now() - last.created_at < COMMENT_COOLDOWN:
        messages.error(request, _("You're posting a little fast — give it a few seconds."))
        return redirect(f"{course.get_absolute_url()}#discussion")

    comment = form.save(commit=False)
    comment.course = course
    comment.author = request.user
    parent_id = form.cleaned_data.get("parent")
    if parent_id:
        parent = get_object_or_404(Comment, pk=parent_id, course=course)
        # Replying to a reply attaches to its thread root, keeping one level of nesting.
        comment.parent = parent.parent or parent
    comment.full_clean()
    comment.save()
    return redirect(f"{course.get_absolute_url()}#comment-{comment.pk}")


@login_required
@require_POST
def delete_comment(request, slug, pk):
    """Delete a comment; only its author or staff may do so (replies go with it via CASCADE)."""
    comment = get_object_or_404(Comment, pk=pk, course__slug=slug)
    if comment.author_id != request.user.id and not request.user.is_staff:
        return HttpResponseForbidden()
    comment.delete()
    messages.success(request, _("Comment removed."))
    return redirect(f"{comment.course.get_absolute_url()}#discussion")
