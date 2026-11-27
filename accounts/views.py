"""Account views: sign up (then sign in at once) and the student's "my learning" library."""

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import SignUpForm


def signup(request):
    """Create an account, sign the new user in, and send them on to `next` or their library."""
    if request.user.is_authenticated:
        return redirect("courses:list")

    next_url = request.POST.get("next") or request.GET.get("next", "")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        # Only follow `next` if it points back to this site (open-redirect guard).
        if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
            return redirect(next_url)
        return redirect("accounts:learning")
    return render(request, "accounts/signup.html", {"form": form, "next": next_url})


@login_required
def my_learning(request):
    """The student's library: every course they own, newest first."""
    enrollments = request.user.enrollments.select_related("course")
    return render(request, "accounts/learning.html", {"enrollments": enrollments})
