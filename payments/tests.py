"""
Payment flow tests. Stripe is mocked: we test OUR logic (price source,
idempotency, verification, access granting), not Stripe's servers.
"""

from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import stripe
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from courses.models import Course, Enrollment

from . import services
from .models import Order

User = get_user_model()


def paid_session(session_id: str) -> stripe.checkout.Session:
    """A real stripe-python Session object (not a dict), exactly what the API returns."""
    return stripe.checkout.Session.construct_from({"id": session_id, "payment_status": "paid"}, "sk_test")


@override_settings(STRIPE_SECRET_KEY="sk_test_dummy", STRIPE_WEBHOOK_SECRET="whsec_dummy")
class CheckoutTests(TestCase):
    def setUp(self):
        self.course = Course.objects.create(
            slug="paid", title_en="Paid", title_ar="مدفوعة", instructor="T",
            price=Decimal("29.00"), video_url="https://example.com/v.mp4",
        )
        self.user = User.objects.create_user("buyer", "b@example.com", "pass-12345")
        self.client.force_login(self.user)

    def _mock_stripe(self):
        client = mock.MagicMock()
        client.v1.checkout.sessions.create.return_value = SimpleNamespace(id="cs_test_1", url="https://checkout.stripe.com/x")
        return mock.patch.object(services, "_client", return_value=client), client

    def test_checkout_uses_the_database_price_and_redirects_to_stripe(self):
        patcher, client = self._mock_stripe()
        with patcher:
            # A tampered price in the POST body must be ignored.
            response = self.client.post(reverse("payments:checkout", args=["paid"]), {"price": "0.01"})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response["Location"], "https://checkout.stripe.com/x")
        params = client.v1.checkout.sessions.create.call_args.kwargs["params"]
        self.assertEqual(params["line_items"][0]["price_data"]["unit_amount"], 2900)
        order = Order.objects.get()
        self.assertEqual(order.stripe_session_id, "cs_test_1")
        self.assertEqual(order.status, Order.Status.PENDING)
        # An idempotency key is always sent.
        self.assertTrue(client.v1.checkout.sessions.create.call_args.kwargs["options"]["idempotency_key"])

    def test_course_stays_locked_until_payment_is_confirmed(self):
        patcher, _ = self._mock_stripe()
        with patcher:
            self.client.post(reverse("payments:checkout", args=["paid"]))
        self.assertFalse(self.course.is_unlocked_for(self.user))

    def test_fulfill_is_idempotent(self):
        Order.objects.create(user=self.user, course=self.course, amount=29, stripe_session_id="cs_1")
        services.fulfill_order(paid_session("cs_1"))
        services.fulfill_order(paid_session("cs_1"))  # webhook + redirect both arrive
        self.assertEqual(Enrollment.objects.count(), 1)
        self.assertEqual(Order.objects.get().status, Order.Status.PAID)

    def test_unpaid_session_grants_nothing(self):
        Order.objects.create(user=self.user, course=self.course, amount=29, stripe_session_id="cs_2")
        services.fulfill_order(stripe.checkout.Session.construct_from({"id": "cs_2", "payment_status": "unpaid"}, "sk_test"))
        self.assertFalse(Enrollment.objects.exists())

    def test_success_page_verifies_with_stripe_then_unlocks(self):
        Order.objects.create(user=self.user, course=self.course, amount=29, stripe_session_id="cs_3")
        with mock.patch.object(services, "retrieve_session", return_value=paid_session("cs_3")):
            response = self.client.get(reverse("payments:success") + "?session_id=cs_3")
        self.assertRedirects(response, self.course.get_absolute_url(), fetch_redirect_response=False)
        self.assertTrue(self.course.is_unlocked_for(self.user))

    def test_success_page_rejects_someone_elses_session(self):
        thief = User.objects.create_user("thief", "t@example.com", "pass-12345")
        Order.objects.create(user=self.user, course=self.course, amount=29, stripe_session_id="cs_4")
        self.client.force_login(thief)
        self.assertEqual(self.client.get(reverse("payments:success") + "?session_id=cs_4").status_code, 404)

    def test_webhook_rejects_bad_signatures(self):
        response = self.client.post(reverse("stripe_webhook"), data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="nope")
        self.assertEqual(response.status_code, 400)

    def test_webhook_completes_the_order(self):
        Order.objects.create(user=self.user, course=self.course, amount=29, stripe_session_id="cs_5")
        event = stripe.Event.construct_from(
            {"type": "checkout.session.completed", "data": {"object": {"object": "checkout.session", "id": "cs_5", "payment_status": "paid"}}},
            "sk_test",
        )
        with mock.patch.object(services, "construct_webhook_event", return_value=event):
            response = self.client.post(reverse("stripe_webhook"), data=b"{}", content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.course.is_unlocked_for(self.user))

    def test_stripe_outage_shows_a_friendly_message(self):
        client = mock.MagicMock()
        client.v1.checkout.sessions.create.side_effect = stripe.APIConnectionError("down")
        with mock.patch.object(services, "_client", return_value=client):
            response = self.client.post(reverse("payments:checkout", args=["paid"]))
        self.assertRedirects(response, self.course.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(Order.objects.get().status, Order.Status.CANCELED)

    def test_free_course_enrols_without_stripe(self):
        free = Course.objects.create(slug="free", title_en="F", title_ar="م", instructor="T", price=0, video_url="https://e.com/a.mp4")
        self.client.post(reverse("payments:checkout", args=["free"]))
        self.assertTrue(free.is_unlocked_for(self.user))

    @override_settings(STRIPE_SECRET_KEY="")
    def test_missing_keys_do_not_create_orders(self):
        self.client.post(reverse("payments:checkout", args=["paid"]))
        self.assertFalse(Order.objects.exists())

    def test_checkout_requires_login(self):
        self.client.logout()
        response = self.client.post(reverse("payments:checkout", args=["paid"]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])
