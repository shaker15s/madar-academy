"""
Staff control panel.

Django's /admin/ remains available for power users; this dashboard is the
friendly, on-brand place where the academy manager adds courses and posts
and sees how sales are going.
"""

from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from blog.models import Post
from courses.models import Course, Enrollment
from payments.models import Order

from .forms import CourseForm, PostForm


def staff_required(view):
    """
    Visitors are sent to sign in; signed-in students get a 403.

    (Sending a signed-in student to the login page would loop forever, because
    the login page redirects signed-in users straight back to `next`.)
    """

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


@staff_required
def overview(request):
    """Sales and content summary: revenue, student counts, recent orders, courses and posts."""
    paid = Order.objects.filter(status=Order.Status.PAID)
    month_ago = timezone.now() - timedelta(days=30)
    context = {
        "revenue": paid.aggregate(total=Sum("amount"))["total"] or 0,
        "revenue_30d": paid.filter(paid_at__gte=month_ago).aggregate(total=Sum("amount"))["total"] or 0,
        "students": Enrollment.objects.values("user").distinct().count(),
        "enrollments": Enrollment.objects.count(),
        "recent_orders": paid.select_related("user", "course")[:6],
        "courses": Course.objects.annotate(n_students=Count("enrollments", distinct=True)),
        "posts": Post.objects.all()[:6],
    }
    return render(request, "dashboard/overview.html", context)


def _save_form(request, form_class, instance, template, success_message):
    """Shared create/edit handler: one place for validation, files and messages."""
    form = form_class(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        # Posts (not courses) have an author: stamp the staff member who first saves it.
        if hasattr(obj, "author_id") and not obj.author_id:
            obj.author = request.user
        obj.save()
        messages.success(request, success_message)
        return redirect("dashboard:overview")
    return render(request, template, {"form": form, "object": instance})


@staff_required
def course_form(request, pk=None):
    """Create a course (no pk) or edit an existing one."""
    course = get_object_or_404(Course, pk=pk) if pk else None
    return _save_form(request, CourseForm, course, "dashboard/course_form.html", _("Course saved."))


@staff_required
def post_form(request, pk=None):
    """Create a journal post (no pk) or edit an existing one; new posts record their author."""
    post = get_object_or_404(Post, pk=pk) if pk else None
    return _save_form(request, PostForm, post, "dashboard/post_form.html", _("Post saved."))
