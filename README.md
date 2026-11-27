# Madar · مدار — a bilingual online programming academy

**Live demo:** https://shaker1.pythonanywhere.com
(admin: `admin` / `admin123` · test card: `4242 4242 4242 4242`, any future date, any CVC)


A Django site that sells programming courses. Every course is **locked**; after a
successful **Stripe** payment it opens **for the buyer only**: one lesson video and a
discussion (comments + replies) underneath it. The site is fully **Arabic (RTL) and
English**, has a **journal** (blog) app, and a **staff dashboard** for adding courses.

## Requirements → where they live

| Requirement | Where |
|---|---|
| Stripe payment | `payments/services.py` (Checkout Session, idempotent fulfilment), `payments/views.py` (checkout, success, webhook) |
| AR / EN switcher in the top bar | `templates/partials/_header.html` (Django `set_language`), `locale/ar/` |
| Dashboard to add courses | `dashboard/` (`/ar/dashboard/`, staff only) + Django admin at `/admin/` |
| Courses locked until bought, open to the buyer only | `Course.is_unlocked_for()` in `courses/models.py`, checked in every view that shows the video or comments |
| One video per course | `Course.video_file` (streamed by `courses.views.stream_video` after an access check, with HTTP Range) or `Course.video_url` |
| Comments and replies under the video | `courses.models.Comment` (`parent` = reply), `courses/views.py` |
| Blog as a separate app | `blog/` |
| Deployed | `render.yaml` + `build.sh` (Render, Postgres) |

## Project layout

```
config/      settings (12-factor, env vars), urls (language-prefixed)
core/        home page, shared model mixins, icon tag, cover view, management commands
accounts/    sign up / sign in / "My courses"
courses/     Course, Enrollment, Comment — access rules and the discussion
payments/    Order + Stripe Checkout + webhook
blog/        the journal
dashboard/   staff panel (create / edit courses and articles, sales overview)
templates/   one folder per app + partials/
static/      css/app.css, js/app.js, icons/ (Lucide), img/ + video/ (see static/CREDITS.md)
locale/ar/   Arabic translations (compiled by `manage.py compiletranslations`)
```

## How a purchase works

1. `POST /checkout/<slug>/` creates a pending `Order` with the **price taken from the
   database** (never from the request) and a Stripe Checkout Session. The order's UUID is
   the Stripe idempotency key, so a retried request can't create two sessions.
2. The student pays on Stripe's hosted page; card data never reaches this server.
3. Stripe redirects back **and** calls the webhook. Both call `fulfill_order()`, which
   locks the order row, marks it paid and creates the `Enrollment`. Running it twice is a
   no-op. The success page verifies with Stripe instead of trusting the URL.
4. Free courses (price 0) enrol instantly without Stripe.

## Bilingual content

UI strings use Django i18n (`{% translate %}`, `gettext`). Course and article content
has one column per language (`title_en` / `title_ar`); `core.models.BilingualMixin`
makes `course.title` return the visitor's language, falling back to the other one.
Every URL is prefixed (`/ar/…`, `/en/…`), and the switcher keeps you on the same page.
CSS uses logical properties (`margin-inline-start`, not `margin-left`), so RTL and LTR
share one stylesheet; the code editor is deliberately forced LTR, as code is. A test fails if a template string has no Arabic translation.

## Run it locally

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo        # 6 courses, 5 articles and the demo admin account
python manage.py runserver
```

Open <http://localhost:8000/> (it redirects to `/ar/`).

## Demo accounts

This is a graduation project with fake data, so the accounts are public on purpose.

| Role | Username | Password | What it can do |
|---|---|---|---|
| Admin | `admin` | `admin123` | Dashboard at `/ar/dashboard/` (add courses and articles, see sales) and Django admin at `/admin/` |
| Student | create your own at `/ar/accounts/signup/` | | Buy and watch courses, comment |

The free course ("Git and the command line") needs no payment, so it is the quickest way
to see the unlock animation and the discussion.

**Payments** need a Stripe test key in `.env` (see the next section).

### Trying a payment (test mode, no real money)

Put a Stripe **test** secret key in a `.env` file next to `manage.py`:

```
STRIPE_SECRET_KEY=sk_test_...
```

Then open any paid course, press the buy button and pay with Stripe's test card
`4242 4242 4242 4242`, any future expiry date and any CVC. Test mode never moves real money.
The success page asks Stripe directly whether the payment succeeded, so the webhook is
optional when running locally.

## Tests

```bash
python manage.py test
```

37 tests cover access control (visitor / non-buyer / buyer / staff), video streaming
with Range requests, comments and replies (permissions, nesting, escaping, cooldown),
the payment flow with Stripe mocked (database price, idempotency, webhook signature,
other users' sessions, outages, free courses, Stripe's $0.50 minimum), both languages,
the dashboard (including no redirect loop for students), the cover view against path
traversal, and translation coverage.

## Deploy (Render)

Nothing has to be typed into Render's dashboard.

1. On Render choose **New → Blueprint** and pick this repository.
2. `render.yaml` creates the web service and a free Postgres database; `build.sh` installs
   the requirements, collects static files, migrates and seeds the demo content (including
   the `admin` account). Render sets the secret key and the app's own hostname itself; the
   only value it asks for is `STRIPE_SECRET_KEY` (a Stripe test key).
3. Open the URL Render gives you and sign in as `admin` / `admin123`.

Good to know:

- Render's free web service sleeps after a while, so the first request can take a minute.
  Its free Postgres database expires after 30 days; creating the Blueprint again makes a new one.
- Render's disk is temporary, so videos uploaded from the dashboard disappear on redeploy.
  The demo courses use a video link, which is unaffected. For real uploads, point
  `STORAGES["default"]` at S3/R2.
- Stripe's success page checks the payment with Stripe directly, so payments work without a
  webhook. If you want the webhook as well, add an endpoint in Stripe at
  `https://<your-app>.onrender.com/stripe/webhook/` for `checkout.session.completed`,
  `checkout.session.async_payment_succeeded`, `checkout.session.expired` and
  `checkout.session.async_payment_failed`, then set `STRIPE_WEBHOOK_SECRET` on the service.

## Design

The idea: **a course is a pass** — you buy it once and it admits you alone. Every
surface is a piece of that stationery (notched passes, perforations, a scalloped
footer). Night-navy ground for people who study after work; Readex Pro for Arabic and
Latin; JetBrains Mono only inside real code. The home page has one live thing: an
editor where you pick a track, type your name and run the first line of the course.
Photos and clips are real (Pexels licence); icons are Lucide (ISC). See `static/CREDITS.md`.

Demo instructors, prices and articles are sample content to replace before launch.
`seed_demo` only creates what is missing, so edits made in the dashboard survive deploys.
