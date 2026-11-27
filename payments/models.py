"""An Order is the academy's own record of one Stripe Checkout attempt."""

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import TimeStampedModel
from courses.models import Course


class Order(TimeStampedModel):
    """One purchase attempt: pending until Stripe confirms payment, then paid (or canceled)."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PAID = "paid", _("Paid")
        CANCELED = "canceled", _("Canceled")

    # Public id sent to Stripe as client_reference_id and used as the idempotency key,
    # so we never expose sequential database ids.
    reference = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="orders")
    # Amount is copied from the course at checkout time: later price edits never rewrite history.
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    currency = models.CharField(max_length=3, default="usd")
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    stripe_session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.reference} · {self.course} · {self.status}"

    @property
    def amount_in_cents(self) -> int:
        """Stripe wants the smallest currency unit as an integer."""
        return int(round(self.amount * 100))
