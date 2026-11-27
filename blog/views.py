"""Public journal views (published posts only)."""

from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, render

from .models import Post


def post_list(request):
    """Paginated list of published posts, nine per page."""
    page = Paginator(Post.objects.published(), per_page=9).get_page(request.GET.get("page"))
    return render(request, "blog/list.html", {"page": page})


def post_detail(request, slug):
    """One published post, with two other recent posts suggested below it."""
    post = get_object_or_404(Post.objects.published(), slug=slug)
    more = Post.objects.published().exclude(pk=post.pk)[:2]
    return render(request, "blog/detail.html", {"post": post, "more": more})
