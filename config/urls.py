"""
Root URL map (`ROOT_URLCONF`).

- Language-neutral endpoints (Stripe webhook, language switcher, admin)
  live outside `i18n_patterns` so their address never changes.
- Every human-facing page lives under /ar/ or /en/; each app owns its own urls.py.
"""

from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path
from django.views.i18n import set_language

from payments.views import stripe_webhook

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/setlang/", set_language, name="set_language"),
    # Stripe calls this directly; it must not be language-prefixed or CSRF-protected.
    path("stripe/webhook/", stripe_webhook, name="stripe_webhook"),
]

urlpatterns += i18n_patterns(
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("courses/", include("courses.urls")),
    path("checkout/", include("payments.urls")),
    path("journal/", include("blog.urls")),
    path("dashboard/", include("dashboard.urls")),
    prefix_default_language=True,
)

# MEDIA files are intentionally NOT exposed via static() even in DEBUG,
# because course videos must pass the enrollment check in courses.views.

# Branding for Django's built-in admin.
admin.site.site_header = "Madar · مدار"
admin.site.site_title = "Madar admin"

# Branded 404 page (Django only uses it when DEBUG is off).
handler404 = "core.views.not_found"
