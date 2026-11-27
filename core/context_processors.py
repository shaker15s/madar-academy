"""Template context available on every page (text direction, payment flags)."""

from django.conf import settings
from django.utils.translation import get_language_bidi


def site(request):
    """Expose layout direction and Stripe configuration state to all templates."""
    return {
        # Used on <html dir="…"> and to flip directional icons.
        "TEXT_DIR": "rtl" if get_language_bidi() else "ltr",
        # Lets templates explain "payments not configured" instead of crashing.
        "PAYMENTS_ENABLED": bool(settings.STRIPE_SECRET_KEY),
        # Only test keys get the "pay with 4242…" hint.
        "PAYMENTS_TEST_MODE": settings.STRIPE_SECRET_KEY.startswith("sk_test_"),
    }
