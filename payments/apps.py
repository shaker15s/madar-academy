"""App configuration for `payments` (Stripe Checkout and orders)."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PaymentsConfig(AppConfig):
    """Stripe Checkout and orders."""
    name = "payments"
    verbose_name = _("Payments")
