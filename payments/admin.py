"""Django admin for orders; money and Stripe fields are read-only so history can't be rewritten."""

from django.contrib import admin

from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """Read-mostly view of orders: amounts and Stripe ids cannot be edited."""
    list_display = ("reference", "user", "course", "amount", "status", "paid_at", "created_at")
    list_filter = ("status",)
    search_fields = ("reference", "stripe_session_id", "user__email")
    readonly_fields = ("reference", "stripe_session_id", "paid_at", "amount", "currency")
