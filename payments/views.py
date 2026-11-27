"""Checkout views: start a purchase, handle Stripe's redirects, and receive its webhook."""

import logging

import stripe
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from courses.models import Course, Enrollment

from . import services
from .models import Order

logger = logging.getLogger(__name__)


@login_required
@require_POST
def checkout(request, slug):
    """Start buying a course. Free courses are granted immediately."""
    course = get_object_or_404(Course.objects.published(), slug=slug)

    if course.is_unlocked_for(request.user):
        return redirect(course)

    if course.is_free:
        Enrollment.objects.get_or_create(user=request.user, course=course)
        request.session["just_unlocked"] = course.slug
        return redirect(course)

    try:
        _order, checkout_url = services.start_checkout(
            user=request.user,
            course=course,
            success_url=request.build_absolute_uri(reverse("payments:success")),
            cancel_url=request.build_absolute_uri(reverse("payments:cancel", args=[course.slug])),
        )
    except services.PaymentsNotConfigured:
        messages.error(request, _("Payments are not configured yet. Please try again later."))
        return redirect(course)
    except stripe.StripeError:
        logger.exception("Stripe checkout failed for course %s", course.slug)
        messages.error(request, _("We couldn't reach the payment provider. Please try again."))
        return redirect(course)

    # 303 tells the browser to follow with a GET to Stripe's hosted page.
    response = redirect(checkout_url)
    response.status_code = 303
    return response


@login_required
def success(request):
    """Stripe sends the student back here. We verify with Stripe; we never trust the URL alone."""
    session_id = request.GET.get("session_id", "")
    order = get_object_or_404(Order, stripe_session_id=session_id, user=request.user)

    if order.status != Order.Status.PAID:
        try:
            services.fulfill_order(services.retrieve_session(session_id))
        except (stripe.StripeError, services.PaymentsNotConfigured):
            logger.exception("Could not verify session %s", session_id)
        order.refresh_from_db()

    if order.status == Order.Status.PAID:
        request.session["just_unlocked"] = order.course.slug
        return redirect(order.course)

    # Rare: payment still processing (e.g. delayed methods). The webhook will finish it.
    return render(request, "payments/pending.html", {"order": order})


@login_required
def cancel(request, slug):
    """Stripe sends the student here if they abandon checkout; nothing was charged."""
    course = get_object_or_404(Course, slug=slug)
    messages.info(request, _("Checkout canceled — you haven't been charged."))
    return redirect(course)


@csrf_exempt  # Stripe can't send a CSRF token; the signature check replaces it.
@require_POST
def stripe_webhook(request):
    """
    Receive Stripe events: unlock the course on payment, cancel the order on expiry/failure.

    The signature is verified against the raw body before anything else is trusted.
    """
    try:
        event = services.construct_webhook_event(
            request.body, request.headers.get("Stripe-Signature", "")
        )
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest("invalid signature")

    session = event["data"]["object"]
    if event["type"] in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
        services.fulfill_order(session)
    elif event["type"] in {"checkout.session.expired", "checkout.session.async_payment_failed"}:
        Order.objects.filter(stripe_session_id=session["id"], status=Order.Status.PENDING).update(
            status=Order.Status.CANCELED
        )

    # Always 200 for handled/ignored events so Stripe doesn't retry forever.
    return HttpResponse(status=200)
