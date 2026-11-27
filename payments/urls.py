"""Checkout routes (the Stripe webhook is mounted outside the language prefix in config/urls.py)."""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("success/", views.success, name="success"),
    path("<slug:slug>/", views.checkout, name="checkout"),
    path("<slug:slug>/cancel/", views.cancel, name="cancel"),
]
