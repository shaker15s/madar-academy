"""Core routes: the home page and public cover images."""

from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("covers/<path:name>", views.cover, name="cover"),
]
