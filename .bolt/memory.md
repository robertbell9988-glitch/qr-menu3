# Project memory

## Product intent & audience

- QR Menu SaaS: restaurants get a digital menu accessible via QR code; two user roles — platform super-admin and restaurant owners.
- Super-admin manages restaurants, owners, payment/subscription status. Owners manage their own menu (categories, items, ordering, availability) and QR codes. Diners view the public menu via `/menu/<restaurant-slug>/`.
- Project was migrated from another Bolt account; the standing directive is to **continue, not rebuild** — preserve existing files, UI, architecture, and working functionality; audit before changing.

## Brand personality & voice

- Clean, practical SaaS tool aesthetic; concise, functional UI copy (no marketing fluff observed).

## Visual design & UX direction

- Django server-rendered templates, Tailwind via CDN, Inter font, emerald "brand" color palette.
- Consistent sidebar-shell layout for both admin and owner panels; styled auth pages.
- Public menu page uses category tabs for filtering.
- Preserve existing templates/components; no redesigns.

## Decisions, constraints & rationale

- Stack: Django 5.2, SQLite, Pillow + qrcode (QR generation). Four apps: `accounts` (auth, role redirects), `restaurants` (models, forms, QR), `menus` (public menu), `dashboard` (super-admin + owner panels).
- Models: Restaurant, Profile (owner↔restaurant), Category, MenuItem — with slug generation and tenant-isolation guards.
- Migration-loss repairs made (all verified working):
  - Recreated missing `restaurants/urls.py` (left empty; root config includes it).
  - `requirements.txt` created (Django, Pillow, qrcode); deps installed.
  - Initial migrations generated and applied (folders were empty).
  - Removed stray duplicate `{% block content %}` in `templates/dashboard/shell.html`.
  - Fixed "Change Password" `{% url %}` names in both sidebar templates (were pointing to nonexistent name under `accounts` namespace).
  - Restaurant list: replaced invalid `select_related` on reverse FK with `prefetch_related`.
  - Owner-edit view now passes `profile` to its template.
  - Created empty `static/` folder; created empty superuser + demo owner (`owner1` / Demo Bistro, menu at `/menu/demo-bistro/`). Credentials stored outside memory; reset via Django if needed.
- Known harmless leftovers left untouched: no-op method in owner form, unused import in `qr.py`, stub `restaurants/views.py`, empty test stubs.
- Convention: smallest possible diff; never overwrite DB config/env settings; explain before large changes.

## Open questions & assumptions

- Subscription expiry is modeled (`subscription_end`, payment status) but has no automated check/cron yet — candidate next feature.
- Test files are empty stubs — test coverage not started.
- Whether `restaurants/views.py` stub should ever gain routes (currently nothing references it).
- SQLite assumed fine for now; production DB/deploy strategy undiscussed.