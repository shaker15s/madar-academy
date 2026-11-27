"""Course routes: catalogue, detail page, protected video stream and discussion actions."""

from django.urls import path

from . import views

app_name = "courses"

urlpatterns = [
    path("", views.course_list, name="list"),
    path("<slug:slug>/", views.course_detail, name="detail"),
    path("<slug:slug>/video/", views.stream_video, name="video"),
    path("<slug:slug>/comments/", views.add_comment, name="comment"),
    path("<slug:slug>/comments/<int:pk>/delete/", views.delete_comment, name="comment_delete"),
]
