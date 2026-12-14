# Project memory

## Product intent & audience

- QR Menu SaaS: restaurants get a digital menu accessible via QR code; two user roles — platform super-admin and restaurant owners.
- Super-admin manages restaurants, owners, payment/subscription status. Owners manage their own menu (categories, items, ordering, availability) and QR codes. Diners view the public menu via `/menu/<restaurant-slug>/`.
- Migrated project; standing directive is to **continue, not rebuild** — preserve existing files, UI, architecture, and working functionality; audit before changing. Phase 2 (production readiness/security hardening) completed.

## Brand personality & voice

- Clean, practical SaaS tool aesthetic; concise, functional UI copy. User-friendly validation messages expected on form errors.

## Visual design & UX direction

- Django server-rendered templates, Tailwind via CDN, Inter font, emerald "brand" palette; sidebar-shell layout for admin and owner panels; styled auth pages; public menu uses category tabs.
- Template block convention: base template outputs both a `body` block and a `content` block — child templates may use either (this fixed previously blank auth pages).
- Preserve existing templates/components; no redesigns; mobile responsiveness checked without visual changes.

## Decisions, constraints & rationale

- Stack: Django 5.2, SQLite, Pillow + qrcode. Apps: `accounts`, `restaurants`, `menus`, `dashboard`.
- Models: Restaurant, Profile (owner↔restaurant), Category, MenuItem — slug generation with auto-dedup, tenant-isolation guards.
- Security posture (verified by tests): all owner views/actions filter by own restaurant; cross-tenant edits/deletes return 404; products can't link to another restaurant's category (form + model enforced); admin-only fields (active, payment status, subscription dates) not settable via forged forms; state changes require POST; CSRF enforced; logout invalidates session; anonymous users redirect to login; QR codes encode unique per-restaurant slugs.
- Production hardening: secret key required from env in production (refuses to boot without it), configurable `ALLOWED_HOSTS`, debug-off activates HSTS, SSL redirect, clickjacking/X-content-type protections, HttpOnly cookies. No hardcoded secrets anywhere.
- Subscription expiry: automated sweep flips `paid` → `expired` past `subscription_end` (runs on admin dashboard, owner dashboard, and public menu loads); no data deleted, admin can re-mark paid.
- Uploads: 2 MB size limit on logo/product images with friendly validation message.
- Test suite: 30 passing tests covering auth, role redirects, access control, nine tenant-isolation attacks, admin-only field protection, public menu visibility rules, slug uniqueness, expiry behavior. Convention: run tests after each major change.
- Fixed pre-existing bug: auth templates used a `content` block never rendered by `base.html` (login/password pages were blank); fixed in base template.
- Demo owner account + demo restaurant exist locally only; never use as production accounts. Credentials stored outside memory.
- Convention: smallest possible diff; never overwrite DB config/env settings; no destructive migrations or data deletion; never claim a feature works without testing it.

## Open questions & assumptions

- Image content-type validation (not just size) proposed as Phase 3 work.
- Tailwind via CDN should eventually be replaced with a compiled build for performance.
- SQLite assumed fine for now; production DB/deploy strategy still undiscussed. Migrations must be run on production DB before launch; required env vars: `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, optional `DJANGO_HSTS_SECONDS`, `DJANGO_SECURE_SSL_REDIRECT`.
- `restaurants/views.py` stub still unused; empty test stubs elsewhere may remain.
- Expiry check runs on page loads rather than a cron — may need a scheduled task at scale.