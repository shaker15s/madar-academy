"""
Payment logic, kept out of the views so it can be tested and reused.

Flow
----
1. ``start_checkout``   → creates a pending Order and a Stripe Checkout Session.
2. Student pays on Stripe's hosted page (card data never touches our server).
3. Stripe redirects back AND sends a webhook. Both call ``fulfill_order``.
4. ``fulfill_order`` is idempotent: whichever arrives first unlocks the course,
   the second call is a no-op. The webhook is the source of truth (it still
   arrives if the student closes the tab); the redirect just makes it instant.
"""

import logging

import stripe
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from courses.models import Enrollment

from .models import Order

logger = logging.getLogger(__name__)


class PaymentsNotConfigured(Exception):
    """Raised when STRIPE_SECRET_KEY is missing, so the UI can explain instead of crashing."""


def _client() -> stripe.StripeClient:
    """Build a Stripe client, or raise PaymentsNotConfigured when no secret key is set."""
    if not settings.STRIPE_SECRET_KEY:
        raise PaymentsNotConfigured
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


def start_checkout(*, user, course, success_url: str, cancel_url: str) -> tuple[Order, str]:
    """Create the Order + Stripe session and return (order, Stripe checkout URL).

    The price always comes from the database, never from the request.
    """
    client = _client()  # fail fast before writing anything if Stripe isn't configured
    order = Order.objects.create(
        user=user,
        course=course,
        amount=course.price,
        currency=settings.STRIPE_CURRENCY,
    )
    try:
        session = _create_session(client, order, course, user, success_url, cancel_url)
    except stripe.StripeError:
        # Don't leave a dangling "pending" order behind if Stripe is unreachable.
        order.status = Order.Status.CANCELED
        order.save(update_fields=["status", "updated_at"])
        raise
    order.stripe_session_id = session.id
    order.save(update_fields=["stripe_session_id", "updated_at"])
    return order, session.url


def _create_session(client, order, course, user, success_url, cancel_url):
    """Build the Stripe Checkout Session for one order."""
    return client.v1.checkout.sessions.create(
        params={
            "mode": "payment",
            "client_reference_id": str(order.reference),
            **({"customer_email": user.email} if user.email else {}),
            "line_items": [
                {
                    "quantity": 1,
                    "price_data": {
                        "currency": order.currency,
                        "unit_amount": order.amount_in_cents,
                        "product_data": {"name": course.title_en},
                    },
                }
            ],
            "metadata": {"order": str(order.reference), "course": course.slug},
            # Stripe substitutes {CHECKOUT_SESSION_ID} itself.
            "success_url": f"{success_url}?session_id={{CHECKOUT_SESSION_ID}}",
            "cancel_url": cancel_url,
        },
        # Retries of the same order can never create two sessions.
        options={"idempotency_key": f"checkout-{order.reference}"},
    )


def retrieve_session(session_id: str):
    """Fetch a Checkout Session from Stripe, so the success page can verify payment itself."""
    return _client().v1.checkout.sessions.retrieve(session_id)


def fulfill_order(session) -> Order | None:
    """
    Mark the order paid and grant access. Safe to call any number of times.

    ``session`` is a Stripe Checkout Session. stripe-python objects support
    ``session["key"]`` but not ``session.get("key")``, so only brackets are used.
    """
    if session["payment_status"] != "paid":
        return None

    with transaction.atomic():
        # Lock the row so the redirect and the webhook can't race each other.
        order = (
            Order.objects.select_for_update()
            .filter(stripe_session_id=session["id"])
            .select_related("user", "course")
            .first()
        )
        if order is None:
            logger.warning("Paid session %s has no matching order", session["id"])
            return None
        if order.status != Order.Status.PAID:
            order.status = Order.Status.PAID
            order.paid_at = timezone.now()
            order.save(update_fields=["status", "paid_at", "updated_at"])
        Enrollment.objects.get_or_create(user=order.user, course=order.course)
    return order


def construct_webhook_event(payload: bytes, signature: str):
    """Verify the request really comes from Stripe (raises on a bad signature)."""
    return stripe.Webhook.construct_event(payload, signature, settings.STRIPE_WEBHOOK_SECRET)
