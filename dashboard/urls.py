"""Dashboard routes: overview plus create/edit pages for courses and posts."""

from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("courses/new/", views.course_form, name="course_new"),
    path("courses/<int:pk>/", views.course_form, name="course_edit"),
    path("posts/new/", views.post_form, name="post_new"),
    path("posts/<int:pk>/", views.post_form, name="post_edit"),
]
