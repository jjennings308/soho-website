# SoHo — architecture and feature reference

> Rules for every agent are in `AGENTS.md` (shared) and `AGENTS.project.md` (this project). This file is the
> feature-level reference: specs, decision logs and implementation notes. Where it disagrees with those two
> files, they win; items listed there under **Known gaps** describe code that doesn't follow the standard yet.

Moved from `CLAUDE.md` on 2026-12-05 (shared standard v2, phase 1). Plans are in `docs/plans/`.

## Stack

Standard stack (see AGENTS.md). Alpine.js is vendored at `static/js/alpine.min.js`.

## Commands

### Django dev server
```bash
python manage.py runserver   # .envrc sets config.settings.dev
```

### Tailwind CSS (watch during development)
```bash
npm run dev
# builds static/src/input.css → static/dist/output.css
```

### Tailwind CSS (production build)
```bash
npm run build
```

Tailwind on dev only, `collectstatic` on production — see AGENTS.md *Static files and CSS*. Here the hashed
storage is `config.staticfiles.HashedStaticFilesStorage`.

### Database migrations
```bash
python manage.py makemigrations
python manage.py migrate
```

### Run tests
```bash
python manage.py test
python manage.py test apps.core  # single app
```

### Collect static files
```bash
python manage.py collectstatic
```

## Environment setup

Copy `.env.example` to `.env`. Required variables:
- `SECRET_KEY`
- `DB_PASSWORD` (PostgreSQL; dev also uses `DB_NAME`, `DB_USER`, `DB_HOST`, `DB_PORT`)
- `DJANGO_SETTINGS_MODULE` — `config.settings.dev` locally, set in your `.envrc` (`manage.py` defaults to `prod`)

direnv sets `DJANGO_SETTINGS_MODULE` on the dev machine (see AGENTS.md). The dev PostgreSQL service for this
project runs on port **5433**.

## Architecture

### Apps

| App | Responsibility |
|-----|---------------|
| `apps.core` | Site settings singleton, page views, banners, 50/50 panels, home page, color schemes, site popup, event inquiries, reviews (see Reviews section) |
| `apps.menu` | Menu items, categories, menus, promotions; full/limited menu mode |
| `apps.content` | Content slot/block CMS system for editable copy |
| `apps.events` | Event calendar driving limited-menu mode (game days, etc.) |
| `apps.media` | Site-wide media library — images and video. Drives the public `/gallery/` page and supplies media to banners, menu items, categories, popups, and any other use point. Replaces `apps.gallery`. |
| `apps.members` | Mailing list, member accounts, future photo submissions |
| `apps.bookings` | **Planned — not yet built.** Private event lifecycle: inquiry → booking → planning → confirmed → completed. Replaces `EventInquiry` in `apps.core` when built. Covers customer communications, audit trail, templated emails, custom event menus, and staff assignment. |
| `apps.staff` | Purpose-built staff portal — no Django admin required for day-to-day ops |
| `apps.social` | Social channels (`SocialChannel`) and link-in-bio buttons (`QuickLink`); review pages `/social/a|b|c/`. See *Social app* |

`django-media-manager` has been removed from the project — do not reference it.

### Base models (`apps/core/models.py`)

All domain models inherit from one of:
- `TimeStampedModel` — adds `created_at` / `updated_at`
- `ScheduledModel(TimeStampedModel)` — adds `is_active`, `active_from`, `active_until`; exposes `.objects.active()` queryset and `.is_currently_active` property
- `RecurrenceMixin` — adds `days_of_week` JSONField; use alongside `ScheduledModel`

### Content system (`apps/content/`)

Copy is managed through a slot/block pattern:
- **`ContentSlot`** — a named placeholder referenced in templates by slug (e.g. `about_header`)
- **`ContentBlock`** — a versioned, schedulable piece of rich-text content assigned to a slot; only one block per slot is active at a time
- **`ContentGroup`** — groups related slots into a named surface (e.g. a banner); fetched via `{% get_content_group 'slug' as group %}` in 3 queries with all slots+blocks prefetched

Template usage:
```django
{% load content_tags %}
{% get_active_block 'about_header' as block %}
{% if block %}<h1>{{ block.body|safe }}</h1>{% endif %}

{% render_content_block 'catering_body' css_class='prose' %}

{% get_content_group 'hero_banner' as group %}
{% for slot in group.title_slots %}...{% endfor %}
```

### Design system enforcement — CRITICAL

The general rule (no colours in page templates) is in AGENTS.md *Templates and design system*. How it applies here:

**The correct pattern:**
```django
{# about.html — correct #}
{% include "core/components/banner_full.html" with banner=about_banner %}
{% include "core/components/50_50.html" with left_panel=left_panel right_panel=right_panel %}
```

**The forbidden pattern — never do this in a page template:**
```django
{# about.html — WRONG #}
<section style="background-color: var(--color-bg-primary);">
  <h1 style="color: var(--color-text-primary);">About SoHo</h1>
</section>
```

- Colours belong only in the component templates (`banner_full.html`, `50_50.html`, `_panel_side.html`), driven by model fields (`banner.bg_color`, `panel.text_color`).
- If a section needs colour control, it must be a `Banner` or `PanelSide` record — not an inline-styled `<section>` in the page template.
- Everything else is a class in the "Public site" section of `static/src/input.css` (S6b moved about 260 inline colour
  styles there, one class per distinct style), or a token in its `@theme` block (e.g. `--color-event-*` for the
  events calendar). A promo menu's scheme colours go through `menu/components/promo_colors.html`.

`apps/core/tests/test_template_colours.py` fails on a `<style>` block, an inline colour (including Alpine `:style`) or
a colour hover handler in any page template; emails, component templates and `templates/admin/` are exempt.

### Menu color rules — CRITICAL

Menu templates have an additional specific rule about color sources:

**Only `menu_type='promo'` menus may use custom colors.** All other menu types use standard theme variables exclusively.

| menu_type | Color source | How |
|-----------|-------------|-----|
| `promo` | `PromoColorScheme` | `menu.resolve_colors()` → `--color-promo-*` CSS vars |
| `food` | Standard theme | `var(--color-bg-*)`, `var(--color-text-*)` only |
| `drink` | Standard theme | Same as above |
| `weekly_specials` | Standard theme | Same as above |
| `event_food` | Standard theme | Same as above |
| `event_drinks` | Standard theme | Same as above |

**The `--color-promo-*` compatibility shim** — `homepage_item_card.html` and `promo_subcat_card.html` use `var(--color-promo-*)` CSS variables internally. Non-promo menu sections that reuse these card templates must map those variables to standard theme colors on the section wrapper:

```css
/* static/src/input.css — the section wrapper takes class="specials-widget" */
.specials-widget {
  --color-promo-primary: var(--color-text-heading);
  --color-promo-accent: var(--color-text-accent);
  --color-promo-text: var(--color-text-primary);
  --color-promo-bg: var(--color-bg-secondary);
  background-color: var(--color-white);
  color: var(--color-text-primary);
}
```

This mapping must NEVER be replaced with hardcoded hex values, custom color picks, or any value not drawn from the standard `--color-*` theme variables.

**If Claude Code is tempted to choose colors for a non-promo menu** — stop. The colors are not a choice. They are always the standard theme variables listed above. Raise a question if the layout requires something that can't be achieved with theme variables.

---

### Menu mode (`apps/menu/`, `apps/events/`)

The menu has two modes — **standard** and **event** — controlled by `EventDay.get_current_menu_mode()`:
1. `SiteSettings.force_full_menu` → standard (highest priority)
2. `SiteSettings.force_game_day_mode` → event
3. Active `EventDay` with `limited_menu=True` and within lead time → event
4. Default → standard

In event mode, views switch to the menus with `role='event_food'` and `role='event_drinks'` instead of `role='default_food'` and `role='default_drinks'`. See the **Menu restructure** section for full detail.

**Note:** `available_game_day` on `MenuItemCategoryAssignment` is deprecated and being removed — do not use it in new code. Item-level filtering is replaced by role-based menu switching.

### Menu data model

Items (`MenuItem`) are a shared library — not owned by any menu. Placement is via two through-tables:
- `MenuCategoryAssignment` — declares which categories a `Menu` shows, and in what order
- `MenuItemCategoryAssignment` — places an item into a category with per-placement `order`, `override_price`, `note`. The `available_game_day` field on this model is deprecated — do not reference it in new code.

The same item can appear in multiple categories at different prices.

`MenuCategory` has a `display_name` field (see Menu enhancements section) — use it in templates instead of `category.name` for public-facing display. `Weekly features` (the `weekly_specials` type; renamed from Weekly specials 2026-12-10) is a first-class `menu_type` with date bounds — see Menu enhancements section.

### Page components

`Banner` and `PanelSide` models (in `apps.core`) drive reusable page sections. See the **Banner and PanelSide restructure** section for full model and template spec.

**Key architectural principle:** `Banner` and `PanelSide` are presentation wrappers only. Content (text, titles, buttons) lives in `ContentGroup` → `ContentSlot` → `ContentBlock`. Colors, images, and layout settings live on the display component. This separation allows the same `ContentGroup` to be assigned to a banner today and a panel tomorrow with no content duplication.

**`as_context()` is removed** from `Banner` and `PanelSide`. Templates access content directly via `banner.content_group.all_slots`. Do not re-implement `as_context()`.

**Button system (`apps/core/templatetags/ui_tags.py` + `button.html`):**
- `render_button(button)` accepts a dict with `label`, `href`, `bg_color`, `text_color`, and optionally `x_on_click`.
- If `x_on_click` is set on the button dict, `button.html` renders a `<button @click="...">` instead of an `<a>` tag — use this to open Alpine modals from `PanelSide` buttons injected in views.
- Example: `catering_right['button'] = {'label': 'Inquire', 'x_on_click': 'inquiryOpen = true'}`
- Button slots in ContentBlocks use `block.button_url == '#open-contact'` sentinel pattern — see content system section.

**CSS button classes (`static/src/input.css`):**
- `btn btn-primary` — gold fill; hover goes transparent with gold border/text.
- `btn btn-secondary` / `btn btn-outline` — same definition (gold outline); hover fills bright gold with lift + shadow.
- `btn btn-ghost` — white outline for use on dark/image backgrounds.

### `SiteSettings` notable fields

Key fields beyond the obvious (name, contact, social): `map_embed_url` (URLField) — Google Maps embed URL shown on the contact/about page. When blank, the embed URL is derived from the address. Editable only via Django admin (not the staff portal) because it rarely changes and the format is sensitive. `reservations_url`, `notification_email`, `force_game_day_mode`, `force_full_menu`, `maintenance_mode`.

### Context processors

`apps.core.context_processors.site_settings` injects `site_settings`, `restaurant_name`, `restaurant_phone`, `restaurant_email`, and `restaurant_address` into every template automatically.

### Theming

Colors are CSS custom properties (`--color-bg-primary`, etc.) registered in the `@theme inline` block at the top of `static/src/input.css` (Tailwind v4, since S5) as `brand-*` and `text-*` utility classes. Color choices for admin-editable fields use slug strings like `bg-primary` / `text-secondary` that map to these variables.

### Color schemes (`apps/core` — `ColorScheme` model)

`ColorScheme` was moved from `apps.menu` to `apps.core` (migration `core/0032`). It is shared across promo menus and site popups. Fields: `name`, `primary_color`, `accent_color`, `text_color`, `bg_color`, `is_default`. Only one scheme can have `is_default=True` — the `save()` method enforces this. Import from `apps.core.models`.

### Site popup (`SitePopup` model in `apps.core`)

Plan: `docs/plans/done/site-popups.md` (done 2026-12-11; all seven phases built). Several popups can be active at once (`activate()` no longer switches the others off); `SitePopup.objects.live(now)` returns the ones that are active and inside `starts_at` / `ends_at`, highest `priority` first, and `get_active()` is its first row. **Which popups a page may offer** is `apps.core.popups.popups_for_request` (live popups the page's `show_on` allows, at most 5; none on staff, admin, members, legal and error pages, and none for logged-in staff), exposed as `popup_candidates` by the context processor `apps.staff.context_processors.site_popups` and included from `base.html`. A Staff Manager's `/?popup_preview=<id>` shows that one popup at once, ignoring its state, dates and what the browser remembers. `core/components/site_popup.html` renders every candidate hidden, and `apps/core/static/core/site_popups.js` shows at most one: the first the visitor qualifies for (a preview always; not `hide_from_subscribers` while `soho_subscribed`; not inside its dismissal window; not a subscribe popup closed 3 times). Dismissal memory is `localStorage` `soho_popup_<id>` = `{until, closes}` (`dismiss_days`). `trigger` is `delay` (`show_delay`) or `scroll` (`scroll_percent`). Wide screens get a modal (dimmed page, focus kept inside) or a slide-in card (never takes focus); under 768px every popup is a bottom sheet of at most 40% of the screen. Umami events `popup-shown`, `popup-closed`, `popup-cta`, `popup-subscribe-click` are sent when `window.umami` exists. The signup form posts a hidden `src` (`footer`, or the popup's source slug).

Fields: content (`title` internal, `heading`, `body` as CKEditor `popup` config, `image`, `cta_label` + `cta_url`, four colour fields); `subscribe_mode` (`none` / `button` / `form`) and `hide_from_subscribers`; `priority`, `starts_at`, `ends_at`; `show_on` (`all_but_menu` / `home` / `all`), `trigger` (`delay` uses `show_delay`, or `scroll` uses `scroll_percent`, 10 to 90), `style` (`modal` / `slide_in`), `dismiss_days`. `clean()` checks the dates and the scroll range. The new fields are stored now and acted on in plan phases 3 and 4. The staff form still has its one "Show email signup form" checkbox, which sets `subscribe_mode='form'` and `hide_from_subscribers`.

Browser memory: `localStorage` key `soho_subscribed` (set on form success, the already-subscribed response and the confirmation page) keeps a popup marked `hide_from_subscribers` closed; other popups still open for subscribers (James, 2026-12-11).

Sign-up sources: each popup has its own `members.SignupSource` (`popup.signup_source`, slug `popup-<pk>`), created by a `members` signal on first save. The link is `SignupSource.popup` (one-to-one, `SET_NULL`) so `members` stays above `core` in the layers; deleting a popup keeps its source and sign-ups (James, 2026-12-11). `SoHoMember.source` records where a member first signed up (set once, `PROTECT`); `subscribe-page` and `footer` are seeded.

Subscribe page: `GET /subscribe/?src=<slug>` (`members/subscribe.html`) shows the form with the source's optional heading and intro and the active interest tick boxes; no popups load there. An unknown, inactive or missing `src` uses `subscribe-page`. The POST sets `SoHoMember.source` only on create (any existing source slug counts, an unknown one records none) and saves ticked interests on create or an unconfirmed retry, only when the form sent `interests_shown` (the footer and popup forms don't). Staff manage sources under Newsletter → Sign-up sources, with QR downloads from `apps/members/qr.py` (`segno`, `SITE_URL/subscribe/?src=<slug>`). The subscribers CSV ends with a `source` column.

Staff editor (`staff/popup/form.html`, `PopupForm`, `apps/staff/static/staff/popup_form.js`): every field, grouped; the picture uses the shared `mediaPicker` in single mode; the preview posts the form's current values to `staff:popup_preview`, which renders `core/components/site_popup.html` for an unsaved instance (pk of the saved popup, or 0) inside `staff/popup/preview_frame.html`, with submits and link clicks blocked so a preview can't sign anyone up. `SitePopup.status()` gives live / scheduled / expired / off; the list sorts by status then priority and counts sign-ups from the popup's source. `duplicate_popup()` (`apps/core/services.py`) copies a popup switched off, and the members signal gives the copy its own source.

### Event inquiries (`EventInquiry` model in `apps.core`)

Captures event booking requests from the public site. Fields: `name`, `email`, `phone`, `preferred_contact`, `event_type`, `guest_count`, `preferred_date`, `menu_preference`, `message`, `status` (new/contacted/closed). Managed via the staff portal inquiries section.

---

## ⚠️ `apps/gallery/` — DEPRECATED, DO NOT EXTEND

`apps.gallery` is being replaced by `apps.media`. Do not add features, models, or views to `apps.gallery`. See the **Media app** section below for the full spec.

**Migration status:** `apps.gallery` exists on disk and in the database. The physical image files in `media/gallery/` and subdirectories are the authoritative source — they are kept. The existing `GalleryItem` and `GalleryCategory` database records will be dropped and rebuilt under the new `apps.media` models. The public `/gallery/` URL is preserved — it moves to `apps.media` views.

**What to do with `apps.gallery` during the build:**
- Do not delete it until `apps.media` is fully built and verified
- Run both apps simultaneously during transition
- Once `apps.media` is live and all files re-imported, delete `apps.gallery` entirely (models, views, urls, templates, migrations)

---

## Members app (`apps/members/`)

### Decision log

- Named `members` not `newsletter` or `maillist` — the app will grow to cover member accounts and photo submissions; the name reflects the full scope not just Phase 1.
- **Phase 1:** Mailing list only. `SoHoMember` is not linked to a Django `User` yet.
- **Phase 2:** Account activation — Django `User` linked optionally to `SoHoMember` via `OneToOneField(null=True)`. Members who only want emails never need a login.
- **Phase 3:** Customer photo submissions — `GallerySubmission` model, moderation queue in admin.
- Email sending uses Django's standard `send_mail()` and `EmailMessage` throughout — never SMTP-specific code. This keeps the backend swappable: currently Option A (own mail server via `EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'`); future Option C (Brevo/Mailgun via `django-anymail`) is a settings-only change, no code changes required.
- All outbound site email (verification, notifications, newsletters, password resets) routes through `EMAIL_BACKEND` — one setting controls everything.

### Email verification — double opt-in

Signup flow:
1. Customer submits email via subscribe form → `SoHoMember` created with `is_active=False`
2. Verification email sent immediately: *"It looks like you signed up for our email list — please confirm."* Contains a confirm link only (no reject link — anyone who didn't sign up simply ignores the email; a reject link would be a harassment vector).
3. Customer clicks confirm → `is_active=True`, `confirmed_at` set
4. Unconfirmed records older than 7 days are excluded from all sends; a management command can purge them periodically.
5. The confirmation page shows the newsletter interest tick boxes (when active interests exist). Choices save to `members:preferences` (`subscribe/preferences/<unsubscribe_token>/`), the same page every newsletter links to as "Choose what you hear about". Ticking nothing means every newsletter; ticks for hidden interests are kept on save. See `docs/plans/done/newsletter-interests.md`.

### Models

#### `SoHoMember`
Inherits `TimeStampedModel`.

| Field | Type | Notes |
|-------|------|-------|
| `email` | EmailField(unique=True) | Primary identifier |
| `first_name` | CharField(100) | Required at signup |
| `last_name` | CharField(100, blank=True) | Optional |
| `is_email_subscribed` | BooleanField(default=True) | False after unsubscribe |
| `is_active` | BooleanField(default=False) | True after email confirmation |
| `confirmation_token` | UUIDField(default=uuid.uuid4, unique=True) | Used in confirm URL |
| `unsubscribe_token` | UUIDField(default=uuid.uuid4, unique=True) | Used in unsubscribe URL; separate from confirm token |
| `confirmed_at` | DateTimeField(null=True, blank=True) | Set on confirmation |
| `user` | OneToOneField(User, null=True, blank=True) | Phase 2 — linked Django auth user; add then, not now |

#### `Newsletter`
Inherits `TimeStampedModel`. Used to compose and track email sends.

| Field | Type | Notes |
|-------|------|-------|
| `subject` | CharField(200) | Email subject line |
| `body` | CKEditor5Field | Rich text body; composed in Django admin |
| `sent_at` | DateTimeField(null=True, blank=True) | Null = draft; set when send is triggered |
| `recipient_count` | PositiveIntegerField(default=0) | Recorded at send time |
| `sent_by` | FK → User(null=True) | Staff user who triggered the send |

### Admin (`apps/members/admin.py`)

#### `SoHoMemberAdmin`
- `list_display`: email, first_name, last_name, is_active, is_email_subscribed, confirmed_at, created_at
- `list_filter`: is_active, is_email_subscribed
- `search_fields`: email, first_name, last_name
- `readonly_fields`: confirmation_token, unsubscribe_token, confirmed_at
- Bulk actions: `mark_active`, `mark_inactive`, `unsubscribe_selected`
- Export action: CSV export of active subscribers (for backup / future Mailchimp migration)

#### `NewsletterAdmin`
- `list_display`: subject, sent_at, recipient_count, sent_by, created_at
- `readonly_fields`: sent_at, recipient_count, sent_by
- Custom admin action: **"Send to all active subscribers"** — only available on draft newsletters (sent_at is null). Sends via Django's `send_mail()`, records sent_at, recipient_count, sent_by. Filters on `is_active=True` and `is_email_subscribed=True`. Does NOT use a task queue in Phase 1 — acceptable for small lists. Add Celery if list exceeds ~500 and send times become a problem.

### URLs / views

| URL | View | Name | Notes |
|-----|------|------|-------|
| `/subscribe/` | `SubscribeView` | `members:subscribe` | POST only; renders inline success/error |
| `/subscribe/confirm/<uuid:token>/` | `ConfirmView` | `members:confirm` | GET; activates member |
| `/unsubscribe/<uuid:token>/` | `UnsubscribeView` | `members:unsubscribe` | GET; sets is_email_subscribed=False |

Subscribe form is embedded in other pages — not a standalone page. `SubscribeView` returns a partial HTML response for Alpine.js swap. Currently embedded in `templates/partials/_footer.html` inside `<div data-subscribe-widget>`. To embed elsewhere: `{% include 'members/partials/subscribe_form.html' %}` inside a `<div data-subscribe-widget>` container.

### Template structure

```
apps/members/templates/members/
    emails/
        confirm_subscription.html   # verification email (HTML)
        confirm_subscription.txt    # verification email (plain text)
        newsletter.html             # newsletter send wrapper
    partials/
        subscribe_form.html         # embeddable signup widget
    confirm_success.html            # shown after clicking confirm link
    unsubscribe_success.html        # shown after unsubscribing
```

### Email settings — current state (as implemented)

`base.py` sets:
```python
DEFAULT_FROM_EMAIL = 'SoHo Pittsburgh <noreply@sohopittsburgh.com>'
EMAIL_SUBJECT_PREFIX = ''
```

`dev.py` sets:
```python
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
# prints emails to terminal — no real sends in dev
```

`prod.py` hardcodes the SMTP backend and overrides `DEFAULT_FROM_EMAIL` to match the authenticated SMTP user (mail servers reject sends where From ≠ authenticated account):
```python
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
DEFAULT_FROM_EMAIL = config('EMAIL_HOST_USER')  # must match SMTP auth user
EMAIL_HOST = config('EMAIL_HOST')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
EMAIL_HOST_USER = config('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD')
```

`.env` on the VPS holds `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, etc. (never `EMAIL_BACKEND` — see AGENTS.md *Email*).

**Future Option C (Brevo via django-anymail) — settings-only swap, no code changes:**
```python
# pip install django-anymail[brevo]
EMAIL_BACKEND = 'anymail.backends.brevo.EmailBackend'
ANYMAIL = {'BREVO_API_KEY': env('BREVO_API_KEY')}
```

### Phase 2 — Account activation (future, do not build yet)

When photo submissions open, members can activate a login:
- Member visits `/members/activate/` and enters their email
- If a `SoHoMember` exists: send a set-password link; on completion create Django `User` and link via `SoHoMember.user`
- If no record exists: create `SoHoMember` + offer email subscription opt-in during activation
- Members who only want emails are never prompted to activate

### Phase 3 — Customer photo submissions (future, do not build yet)

`GallerySubmission` model (location TBD — `apps.members` or `apps.gallery`):

```python
class GallerySubmission(TimeStampedModel):
    member = models.ForeignKey('members.SoHoMember', on_delete=models.CASCADE)
    image = models.ImageField(upload_to='submissions/')
    caption = models.CharField(max_length=255, blank=True)
    status = models.CharField(choices=['pending','approved','rejected'], default='pending')
    reviewed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
```

Admin "Approve" action promotes the submission to a `GalleryItem` and notifies the member by email via `send_mail()`.

Pre-screening plan:
- Phase 3 launch: file type + size validation only
- If abuse occurs: add AWS Rekognition or Google Vision API for automated content moderation

---

## Staff portal (`apps/staff/`)

Purpose-built dashboard for customer's staff. Intentionally simpler than Django admin — only exposes day-to-day operations.

### Access

- URL: `/staff/` — **not linked anywhere in the public site**. Staff navigate there directly.
- Login: `/staff/login/` — uses Django's built-in auth. Requires `is_staff=True` on the user account.
- `StaffRequiredMixin` enforces `is_staff` on every view; non-staff authenticated users get 403.

### Sections

| URL | What it does |
|-----|-------------|
| `/staff/` | Dashboard — menu mode, subscriber count, draft newsletters, unpublished photos, new inquiries, popup status, today's events, upcoming events, promo menus panel |
| `/staff/menu-mode/` | Toggle menu mode: Automatic / Force Full / Force Game Day. POSTs to `SiteSettings` |
| `/staff/events/` | List upcoming + last 20 past events; add, edit, activate/deactivate, delete |
| `/staff/media/` | Media library — thumbnail grid; publish/hide toggle; upload; import from disk; edit (name, category, alt text); page-retention via `?next=` |
| `/staff/menu/items/` | Menu item list with filters (name, availability, flags); name + Edit (managers) / View (Tier 2) per row open the item page, with `?next=` back to the filtered list; **+ Add Item** (managers) opens `/staff/menu/items/add/` |
| `/staff/menu/items/<pk>/` | Item page — Details and Sizes & add-ons tabs (edit for managers, read-only for Tier 2; one Save), On menus tab (place in categories — saved immediately), Pictures tab (add via thumbnail picker, make main, reorder, remove — saved immediately). See *Menu item editing in the staff portal* |
| `/staff/menu/items/<pk>/images/` | Old images page — now a redirect to the item page's Pictures tab |
| `/staff/newsletter/` | List drafts and sent newsletters; compose new draft (choose its interests); review the audience and send |
| `/staff/newsletter/interests/` | Newsletter interests (the sign-up tick boxes): list with reachable-people counts, add, edit, hide |
| `/staff/popups/` | List, add, edit, delete site popups |
| `/staff/inquiries/` | List event inquiries; filter by status; update status (new/contacted/closed); delete |
| `/staff/help/` | Task-based help for every tier (topics filtered by tier). Each portal page has a "?" icon in its banner (desktop title bar and phone top bar) that opens a short "How this page works" tip linking to its topic (`staff/partials/_page_tip.html`). Content: `apps/staff/help.py` (topics + per-page tips) and `staff/help.html` — tests fail if a portal page has no tip or the two drift apart |
| `/staff/import/` | **Staff Manager tier and above.** Menu and events CSV import (upload → preview → confirm) and per-kind CSV export/templates — see *Menu CSV import / export* and *Events CSV import* |
| `/staff/settings/` | Edit `SiteSettings` (notification email, phone, reservations URL, etc.); manage color schemes (add/edit/delete) |

**Media library page retention:** Edit/cancel/delete on the media edit page all return to the URL that launched the edit. The list page passes `?next={{ request.get_full_path|urlencode }}` on edit links; the edit view threads it through a hidden `<input name="next">` field so POST redirects land back on the same filtered/paginated page. `safe='/'` on the `urlencode` filter keeps path slashes readable.

**Soft-delete for media files:** Deleting a media item via the staff portal moves the physical file to `media/gallery/deleted/` rather than permanently deleting it. The `MediaItem` database record is removed; the file is kept as a safety net. The `import_media_files` command skips `gallery/deleted/` so re-importing does not resurrect deleted items.

### Design decisions

- No models of its own. One data migration (`staff/0001`) creates the `Staff Manager` group used for access tiers (`apps/staff/permissions.py`).
- ~~All styles are inline CSS using brand CSS custom properties~~ — **withdrawn by James 2026-12-05**. Since S6 the portal's colours are `sp-*` classes (and each page's own classes) in the Staff Portal section of `static/src/input.css`; colours from records go through `staff/components/`. Templates have no `<style>` blocks or inline colours (`apps/staff/tests/test_template_colours.py`).
- Alpine.js collapsible sidebar sections (Operations, Content, Tools) with state persisted in `sessionStorage`.
- Newsletter body is edited with CKEditor 5 in the staff portal (`CKEditor5Widget`, config `newsletter`, in `apps/staff/forms.py`); the `Newsletter` model stores it as `CKEditor5Field`.

### Deployment

VPS: `209.46.125.163`, app root `/var/www/soho/`, runs as `www-data`. Service name: `soho.service`.

Branches, release and deploy follow AGENTS.md *Git, release and deploy*. SoHo specifics:

- **Release:** `scripts/release.sh` (deploy only) checks your `main` matches GitHub, then runs `deploy.sh` on the VPS;
  needs `SOHO_SSH=user@host`.
- **Deploy:** `/var/www/soho/scripts/deploy.sh` (replaces the old `soho_full` alias); `--force` re-runs every
  step. Takes a `pg_dump` before pending migrations, checks Gunicorn directly and then nginx (with the basic-auth
  login in `/etc/soho/healthcheck.netrc`), prunes week-old hashed static files. Logs to `logs/deploy.log`. Details,
  error emails, backups and the restore drill: `scripts/README.md`.

The VPS runs its *current* copy of `deploy.sh` — changes to the script take effect on the following deploy.

**After a Django version upgrade** — if admin CSS looks wrong, force a full recollect:
```bash
sudo -u www-data /var/www/soho/.venv/bin/python manage.py collectstatic --clear --noinput
sudo systemctl restart soho.service
```

If uploads fail, fix the media directory's owner:
```bash
sudo chown -R www-data:www-data /var/www/soho/media/
```

### Timezone

`TIME_ZONE = 'America/New_York'` (Eastern). Time handling rules are in AGENTS.md.

---

## Opening hours (`apps/core/`) — spec 2026-12-03, approved by James

One place controls the hours shown everywhere: the footer, the About page, the Restaurant JSON-LD in
`base.html` and the social link-in-bio page's "Open now" line. Managers change them in the staff portal; no
code or content edits are needed.

### Decisions (James, 2026-12-03)

- Hours are data, not typed text: `OpeningHours`, one row per weekday. Managers (Tier 1) edit them in the
  portal; Tier 2 sees them read-only.
- Holidays / special hours: **not now** (a later table of one-off dates would override the weekly rows).
- The About page's hours come from the same table (no separately typed hours anywhere).

### Model — `OpeningHours`

`weekday` (0 = Monday … 6 = Sunday, unique), `opens`, `closes` (TimeField, null when closed), `is_closed`.
`clean()`: an open day needs both times and they can't be equal. A closing time **at or before** the opening
time means after midnight (11:00–00:00, 18:00–02:00). Migration `core/0050` adds the table; `core/0051` fills
the seven rows with the current hours (Sun–Thu 11 AM – 11 PM, Fri–Sat 11 AM – 12 AM) and switches the About
page's `about_page_hours` slot to type Hours.

### Reading the hours — `apps/core/hours.py`

`OpeningWeek.load()` (one query) gives:
- `lines` — display lines grouping neighbouring days with the same hours, the week starting Sunday:
  `("Sunday – Thursday", "11 AM – 11 PM")`, `("Friday & Saturday", "11 AM – 12 AM")`; closed days say "Closed".
- `schema` / `schema_json` — the JSON-LD `openingHoursSpecification` list (days grouped by identical hours,
  closed days left out).
- `status(now=None)` — `is_open`, `closes_at` / `opens_at` and the day it next opens; Eastern time; an
  overnight closing carries into the next day.

Context processor `apps.core.context_processors.opening_hours` adds `opening_hours` (lazy — no query unless a
template uses it) to every template.

### Where they show

- `base.html` JSON-LD: `"openingHoursSpecification": {{ opening_hours.schema_json }}`.
- Footer Hours column: `opening_hours.lines`.
- Content system: a new slot type **Hours** (`ComponentType.HOURS`). Wherever a group has an Hours slot, the
  component templates (`_panel_side.html`, `content_section.html`, `db_banner_full.html`,
  `hero_with_promos.html`) render the table's lines there via `core/components/_hours.html`; the slot's
  block text is ignored and the slot needs no active block.
- **Note under the hours** (James 2026-12-07): `SiteSettings.hours_note`, one line per line, shown under the
  lines in the footer and `_hours.html` (`opening_hours.note_lines`; not in the JSON-LD). Edited on the staff Hours
  page with the hours, one Save. Starts as "Kitchen closes one hour before closing." / "We may stay open later for
  special events." Blank shows nothing.

### Staff portal

`/staff/hours/` (`staff:hours`, `OpeningHoursView`, `staff_access = STAFF`): the seven days with Closed,
Opens and Closes; one Save (managers; POST needs `MANAGER`). Nav: **Hours** in Operations under Menu Mode.
Help: an *Opening hours* topic and an `hours` page tip.

---

## Social app (`apps/social/`) — plan: `docs/plans/social-app.md`

Phases 1–2 built 2026-12-03 (models + seed; concept pages `/social/a|b|c/` awaiting the client's pick).
Decisions (James, 2026-12-03):

- **`SocialChannel` is the single source for social links.** `seed_social` copies Instagram, Facebook, Yelp,
  X and Google (`google_review_url`, else `map_directions_url`) from `SiteSettings`; a channel with no link
  there gets a `REPLACE_ME` URL and `is_active=False`. The footer and the JSON-LD `sameAs` still read
  `SiteSettings` / typed text until a later step moves them to `{% get_social_channels %}`; then the
  `SiteSettings` social fields go. The header and footer icons share `partials/_nav_social.html` (`extra_class`
  `site-nav__social--desktop|--mobile|--footer`), so that step changes one partial.
  Each icon is in its platform's brand colour (`data-social` on the link → `--color-social-*` tokens in
  `input.css`; hover dims it slightly) — decided by James 2026-12-06.
- `seed_social` uses `get_or_create` (not update): re-running never overwrites admin edits.
- `QuickLink.url` accepts `/path`, `http(s)://…` or `#` (a placeholder for a page that doesn't exist yet).
- Concept pages follow the site's real (light) theme; concept C's palette lives as `.soc-c-page` custom
  properties in `input.css`, never in the page template. C's "Coming up" uses real `EventDay`s; A's signup
  includes the working `members/partials/subscribe_form.html`. B's "Open now" uses `OpeningWeek.status()`.
- Pages: `ConceptAView` / `ConceptBView` / `ConceptCView` (`apps/social/views.py`), templates `social/concept_[abc].html`,
  partials `social/partials/channel_icon.html`, `photo_placeholder.html`. All styles are `.soc-*` classes at the end
  of `input.css` (outside the Tailwind layers). B is standalone (own `<head>`, no site nav/footer). Posts, the
  reel and the Google rating are placeholders until the Instagram sync; the hashtag is `HASHTAG` in the views.
  C's "All events" / "Details" link to the site's events calendar (not Facebook), and its sidebar card says
  "Event days" and links to `menu:event_day_menu`.
- **Social posts** (plan `docs/plans/social-posts.md`, James 2026-12-07): staff paste post links on the portal's
  **Social Posts** page (`staff:social_posts`, managers). `SocialPost` stores the cleaned link, platform and id;
  `apps/social/post_links.parse_post_url` checks a link without opening it and refuses share / short links.
  Links are added at the bottom; `SocialPost.shown()` gives the newest `SHOW_COUNT` (6) active ones, newest first,
  and older ones stay in the list "Not shown". A and C show them with each platform's official embed
  (`social/partials/post_embed.html`: Instagram via `instagram_embed.html`, Facebook's plugin iframe, TikTok's Embed Player
  iframe, X's blockquote), the scripts once per page and only for platforms shown (`embed_scripts.html`; served by the
  platforms, so not vendored). Without JavaScript each is a "View this post on …" link. With an empty list A and C
  show the placeholder tiles. B has none. `seed_social` adds the first post into an empty list.

---

## Reviews (`apps/core/`)

Reviews live in `apps.core` — there is no separate `apps.reviews` app. The original plan for one (aggregate ratings, scrapers, member reviews) is kept below under *Future*; nothing there is built.

### Model — `Review` (`apps/core/models.py`)

Inherits `TimeStampedModel`. Default ordering: `['display_order', '-created_at']`.

| Field | Type | Notes |
|-------|------|-------|
| `source` | CharField choices | `manual` / `google` / `yelp` / `opentable` / `rewardsnetwork` (default `google`) |
| `source_id` | CharField(200, blank, indexed) | Platform's review ID — dedup key for imports |
| `reviewer_name` | CharField(100) | |
| `reviewer_location` | CharField(100, blank) | |
| `rating` | PositiveSmallIntegerField 1–5 | Whole stars only; `star_range` / `empty_star_range` properties drive the template |
| `body` | TextField | |
| `is_active` | BooleanField(default=True) | Shown on the site. Imported reviews arrive `False` for staff to curate. This is the "published" flag — there is no `is_published` |
| `is_featured` | BooleanField(default=False) | Eligible for the homepage widget |
| `display_order` | PositiveIntegerField(default=0) | |

Review-platform links ("Review on Google" etc. buttons) are `SiteSettings` fields: `google_review_url`, `yelp_review_url`, `opentable_review_url`, `rewardsnetwork_review_url`.

### Where reviews appear

- **Homepage:** `HomeView` passes `featured_reviews` = active + featured, first 3. Rendered by `{% include "core/components/reviews_section.html" with reviews=featured_reviews %}` (hidden when empty; links to `/reviews/`).
- **`/reviews/`** (`core:reviews`): all active reviews via `{% include "core/components/reviews_section.html" with reviews=reviews as_page=True %}` — adds the h1, leave-a-review buttons and empty state.
- Each card: `core/partials/review_card.html` (text ★ stars coloured with theme variables, source label).

### Managing reviews

- **Staff portal** `/staff/reviews/` (Staff Manager tier): list, activate/deactivate, feature/unfeature, delete, and "Import from Google/Yelp" buttons.
- **Django admin** `ReviewAdmin`: `list_editable` for `is_featured`, `is_active`, `display_order`; filters by source, featured, active, rating.
- **Import:** `python manage.py import_reviews --source=google|yelp`. Google Places API (≤5 reviews/call) and Yelp Fusion API (≤3). Dedups on `source` + `source_id`; ratings clamped to 1–5; imports arrive `is_active=False`. Keys from `.env` via decouple: `GOOGLE_PLACES_API_KEY`, `GOOGLE_PLACE_ID`, `YELP_API_KEY`, `YELP_BUSINESS_ID`.

### Future (not built — do not build without a spec update)

- `AggregateRating` per platform ("4.7 ★ · 312 Google reviews") refreshed by a `refresh_aggregate_ratings` command, shown on the homepage and `/reviews/`.
- Half-star ratings (DecimalField) with SVG rendering; platform logo badges and a "Verified Diner" mark (OpenTable / Rewards Network).
- One-time imports for OpenTable / Rewards Network (prefer a portal CSV export over scraping).
- Member-written reviews (`/reviews/submit/`, requires member accounts — Members Phase 2) with a moderation queue. If built, decide then whether reviews move to their own app.

---

## Menu restructure (`apps/menu/`)

### Decision log

- `menu_type` field already exists on `Menu` — the `weekly_specials` type has been added. See Menu enhancements section for full spec. Do not add other new types without a spec.
- Add a `role` field to `Menu` — this is the only model change to `Menu`.
- The combined `all` menu type is retired. The full menu page renders default food and default drink menus together in the view — no combined menu record is needed. Remove the `all` option from `menu_type` choices only after confirming no menus currently use it and no views/templates reference it. Grep before removing.
- `available_game_day` on `MenuItemCategoryAssignment` is deprecated and replaced entirely by role-based menu switching. Do NOT use `available_game_day` as the basis for populating event menus — the flag was experimental and the menus have evolved since it was introduced. Event menus are built fresh in the admin with deliberate item selections.
- "Game day" terminology replaced throughout by "event" — not all events are games.
- `SiteSettings.force_game_day_mode` rename to `force_event_mode` is desirable for consistency but only if the field rename doesn't break existing references — grep first, treat as a separate step if widely referenced.

### `Menu.role` field

Add to `Menu` model in `apps/menu/models.py`:

```python
ROLE_CHOICES = [
    ('none', 'No special role'),
    ('default_food', 'Default Food Menu'),
    ('default_drinks', 'Default Drinks Menu'),
    ('event_food', 'Event Food Menu'),
    ('event_drinks', 'Event Drinks Menu'),
]

role = models.CharField(
    max_length=20,
    choices=ROLE_CHOICES,
    default='none',
)
```

**Uniqueness enforcement** — only one menu can hold each non-`none` role at a time. Enforce in `Menu.save()`, same pattern as `ColorScheme.is_default`:

```python
def save(self, *args, **kwargs):
    if self.role != 'none':
        # Demote any other menu currently holding this role
        Menu.objects.filter(role=self.role).exclude(pk=self.pk).update(role='none')
    super().save(*args, **kwargs)
```

Reassigning a role to a new menu automatically demotes the previous holder to `role='none'` — no orphaned duplicate roles possible.

### `EventDay.save()` smart default

`EventDay` has `event_type` (the "Game Day" choice is stored as `'game'`) and `home_away` (optional, choices include `home` and `away`). Add to `EventDay.save()` **before** `super().save()`:

```python
def save(self, *args, **kwargs):
    # Smart default for limited_menu on creation only — never overrides staff changes
    if not self.pk and self.event_type == 'game':  # the 'Game Day' choice
        if self.home_away == 'home':
            self.limited_menu = True
        elif self.home_away == 'away':
            self.limited_menu = False
        # home_away is None: no default set — leave limited_menu at its field default
    super().save(*args, **kwargs)
```

Key rules:
- `if not self.pk` — fires on creation only, never on subsequent saves
- Only applies to `event_type == 'game'` — concerts, private parties, and other event types are unaffected and get no automatic default
- Staff can override `limited_menu` freely after creation — the smart default is a convenience, not a constraint
- Example: Steelers make the Super Bowl — away game defaults to `limited_menu=False` on creation; staff flips it to `True` for the watch party. Both steps work correctly
- This logic belongs in the model `save()` not in admin `save_model()` — it must apply everywhere (admin, management commands, shell)

### View logic — `get_active_menus()` helper

Add to `apps/menu/utils.py`:

```python
def get_active_menus() -> dict:
    """
    Returns the correct food and drink menus based on current event mode.
    Always returns a dict — values may be None if no menu holds that role.
    Templates must handle None gracefully.
    """
    from apps.events.models import EventDay
    from apps.menu.models import Menu

    event_mode = EventDay.get_current_menu_mode() == 'limited'

    food_role = 'event_food' if event_mode else 'default_food'
    drinks_role = 'event_drinks' if event_mode else 'default_drinks'

    return {
        'food': Menu.objects.filter(role=food_role).first(),
        'drinks': Menu.objects.filter(role=drinks_role).first(),
        'event_mode': event_mode,
    }
```

Use `.first()` not `.get()` — if no menu holds a role the view receives `None` rather than an exception. This is important during the transition period when roles are being assigned.

Views pass both menus to context:

```python
menus = get_active_menus()
context['food_menu'] = menus['food']
context['drink_menu'] = menus['drinks']
context['event_mode'] = menus['event_mode']
```

### Full menu page template

**Category bar (James 2026-12-07):** the bar at the top of the menu page and the event menu page lists the categories
the page shows, in page order (food then drinks on the full menu; only one menu with `?type=food` / `?type=drinks`),
each a link to its section (`#cat-<slug>`). `menu/partials/category_bar.html`, built from
`apps.menu.utils.shown_categories()`, which uses the same rule as `menu_sections.html` (an available item or an active
option group) and leaves out categories with no public name. It sticks under the nav and scrolls sideways on phones.
It replaced the Food & Beverage / Wine & Spirits / Full Menu tabs; switching between food and drinks is in the nav's
Menu dropdown.

Render food then drinks sequentially — no combined menu record:

```django
{% if food_menu %}
    {% include 'menu/partials/menu_sections.html' with menu=food_menu %}
{% else %}
    <p>Food menu coming soon.</p>
{% endif %}

{% if drink_menu %}
    {% include 'menu/partials/menu_sections.html' with menu=drink_menu %}
{% else %}
    <p>Drinks menu coming soon.</p>
{% endif %}
```

### Event day menu preview URL

Add a `/menu/event-day/` URL that always shows event menus regardless of current mode. Useful for customers planning around upcoming events.

```python
# apps/menu/urls.py
path('event-day/', EventDayMenuView.as_view(), name='event_day_menu'),
# Full name: menu:event_day_menu
```

```python
class EventDayMenuView(TemplateView):
    template_name = 'menu/event_day_menu.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['food_menu'] = Menu.objects.filter(role='event_food').first()
        context['drink_menu'] = Menu.objects.filter(role='event_drinks').first()
        context['is_preview'] = not (EventDay.get_current_menu_mode() == 'limited')
        return context
```

Template shows a banner when `is_preview=True`:
> "This is our event day menu — available during select events. Check our events calendar to see what's coming up."

When `is_preview=False` (event mode is actually active), no banner — this is just the regular menu view.

### Promo menus

Promo menus use `menu_type='promo'` and `role='none'` — unaffected by this restructure. Homepage slot assignment via `homepage_slot` field is unchanged. A future `show_in_event_mode` boolean on `Menu` may be needed to control promo visibility during events — do not add it now, flag with a `# TODO` comment in the promo display logic.

### Migration sequence — follow this order exactly

**Step 1 — Grep first.** Search entire codebase for every reference to:
- `available_game_day`
- `menu_type='all'` and `default='all'`
- `force_game_day_mode`
- `limited_menu` (understand all usages before changing anything)

Document every file and line. Do not proceed until the full list is known.

**Step 2 — Add `Menu.role` field.** `makemigrations`, `migrate`. All existing menus get `role='none'` — no data loss. Commit.

**Step 3 — Add `EventDay.save()` smart default logic.** No migration needed. Commit.

**Step 4 — Add `get_active_menus()` helper** to `apps/menu/utils.py`. Commit.

**Step 5 — Update views and templates.** Replace all `available_game_day` filtering with `get_active_menus()`. Update every template that references `available_game_day`. Commit.

**Step 6 — Add event day preview URL** (`/menu/event-day/`). Commit.

**Step 7 — Staff assigns roles in admin.** Set `default_food`, `default_drinks`, `event_food`, `event_drinks` on the appropriate menus. Build event menus fresh — do not derive from `available_game_day` data.

**Step 8 — Verify both modes.** Use `SiteSettings.force_game_day_mode=True` to simulate event mode without waiting for a real event. Confirm menu pages render correctly in both modes. Confirm preview URL works.

**Step 9 — Remove `available_game_day`.** Only after Step 5 is confirmed working. Remove field from `MenuItemCategoryAssignment`. `makemigrations`, `migrate`. Commit.

**Step 10 — Remove `all` from `menu_type` choices.** Only after confirming no menus use it. Delete the combined menu record from the database. Commit.

**Do not combine steps into a single commit** — each step must be independently revertable.

---

## Media app (`apps/media/`)

### Guiding principle

> **Media is what it is. Gallery is how it's used.**

`MediaItem` is the single source of truth for every image and video on the site. The public `/gallery/` page, menu item images, banner images, category backgrounds, and popups are all consumers of `MediaItem` — none of them own their own files.

### Decision log

- `apps.gallery` is fully replaced by `apps.media` — see deprecation notice above.
- `django-media-manager` is removed — do not reference it.
- `MenuItem` images use a `MenuItemImage` through model (not a direct FK). One item can have multiple images; `is_primary` enforces a single primary image via `save()`. The old `GalleryItem.menu_item` reverse FK is dropped with `apps.gallery`.
- Files on disk in `media/gallery/` and subdirectories are preserved exactly as-is. The import command scans these directories to create `MediaItem` records. No files are moved or renamed.
- `owner_type` separates staff-controlled media from future member submissions at the model level. Staff pickers only ever show `owner_type='staff'` items. Member submissions (`owner_type='member'`) go through a moderation queue before appearing anywhere public.
- Physical file separation: staff files upload to `media/library/` (or existing `media/gallery/` subdirs for re-imported files). Member submissions upload to `media/submissions/`. This makes S3 bucket policy and filesystem permissions straightforward.
- GLightbox is retained for the public gallery lightbox — same CDN, same initialisation pattern.
- `apps.media` is not a Django admin app — all staff interaction is through the staff portal at `/staff/media/`. Django admin registration is for superuser emergency access only.

### Models (`apps/media/models.py`)

All models inherit `TimeStampedModel` from `apps.core.models`.

#### `MediaCategory`

Replaces `GalleryCategory`. Adds `is_gallery_visible` to distinguish public-facing categories from internal library organisation.

| Field | Type | Notes |
|-------|------|-------|
| `name` | CharField(100) | Display name |
| `slug` | SlugField(unique=True) | Auto-generated from name on first save |
| `description` | CharField(255, blank=True) | Shown as subtitle on public gallery page |
| `display_order` | PositiveIntegerField(default=0) | Controls tab order on public gallery |
| `is_published` | BooleanField(default=True) | False = hidden from public gallery; still visible in staff portal |
| `is_gallery_visible` | BooleanField(default=True) | False = internal library category only (e.g. "Banner Images"); never shown as a gallery tab |

```python
class Meta:
    ordering = ['display_order', 'name']
    verbose_name = 'Media Category'
    verbose_name_plural = 'Media Categories'
```

Seeded categories (run `python manage.py seed_media_categories`):

| Order | Slug | Name | is_gallery_visible |
|-------|------|------|--------------------|
| 1 | starters | Starters | True |
| 2 | soups-and-salads | Soups & Salads | True |
| 3 | wraps-and-tacos | Wraps & Tacos | True |
| 4 | sandwiches | Sandwiches | True |
| 5 | burgers | Burgers | True |
| 6 | sides | Sides | True |
| 7 | pizza | Pizza | True |
| 8 | kids | Kids | True |
| 9 | desserts | Desserts | True |
| 10 | drinks | Drinks | True |
| 11 | interior | Interior | True |
| 12 | exterior | Exterior | True |
| 13 | atmosphere | Atmosphere | True |

#### `MediaItem`

The core model. Every image and video on the site is a `MediaItem`.

| Field | Type | Notes |
|-------|------|-------|
| `name` | CharField(200) | Human-readable library name — staff-entered, renameable. E.g. "Burger Hero Shot Summer 2025". Separate from `caption` which is public-facing. |
| `slug` | SlugField(unique=True, blank=True) | Auto-generated from `name` on save. Used internally, not in URLs. |
| `owner_type` | CharField choices: `staff` / `member` | Default `staff`. Controls which pickers can see this item and which moderation rules apply. |
| `media_type` | CharField choices: `image` / `video` | Default `image`. |
| `file` | ImageField(upload_to=`media_upload_path`, blank=True, max_length=500) | Used when `media_type='image'`. |
| `video_url` | URLField(blank=True) | Used when `media_type='video'`. GLightbox auto-detects YouTube / Vimeo / TikTok / MP4. |
| `alt_text` | CharField(255, blank=True) | Accessibility. Also used as fallback caption. |
| `caption` | CharField(255, blank=True) | Public-facing caption shown in gallery lightbox. |
| `category` | FK → MediaCategory (null=True, blank=True, on_delete=SET_NULL) | Primary category for gallery display. |
| `display_order` | PositiveIntegerField(default=0) | Order within category on public gallery. |
| `is_published` | BooleanField(default=False) | False = not shown on public gallery. Staff items default False — must be explicitly published. |
| `uploaded_by` | FK → User (null=True, blank=True, on_delete=SET_NULL) | Staff user who uploaded. Null for imported files. |
| `member` | FK → `members.SoHoMember` (null=True, blank=True, on_delete=SET_NULL) | Populated for member submissions only. |
| `is_approved` | BooleanField(default=True) | Staff items: always True. Member submissions: starts False, set True by staff. |
| `is_flagged` | BooleanField(default=False) | Moderation flag for member submissions. |
| `flagged_reason` | TextField(blank=True) | |

```python
def media_upload_path(instance, filename):
    if instance.owner_type == 'member':
        return f'media/submissions/{filename}'
    return f'media/library/{filename}'
```

**Note on re-imported files:** Files already on disk under `media/gallery/` keep their existing paths when imported — the `file` field stores the relative path as-is. The `media_upload_path` function applies only to new uploads through the staff portal or member submission form.

`save()` auto-generates `slug` from `name` if not set, with collision handling (append `-2`, `-3` etc.). `file_size_display` is a read-only property that returns a human-readable file size string (e.g. "1.2 MB") for use in the staff portal.

```python
class Meta:
    ordering = ['category__display_order', 'display_order', 'name']
```

#### Models that reference `MediaItem`

Each of the following gets a nullable FK to `MediaItem`. All use `on_delete=PROTECT` — attempting to delete a `MediaItem` that is referenced raises an error rather than silently breaking the site. Staff must remove assignments before deleting a media item.

All FKs use `limit_choices_to={'owner_type': 'staff'}` — member submissions never appear in staff assignment pickers.

```python
# apps/core/models.py — PanelSide
image = models.ForeignKey(
    'media.MediaItem', null=True, blank=True,
    on_delete=models.PROTECT,
    limit_choices_to={'owner_type': 'staff'},
    related_name='panels',
)

# apps/core/models.py — SitePopup
image = models.ForeignKey(
    'media.MediaItem', null=True, blank=True,
    on_delete=models.PROTECT,
    limit_choices_to={'owner_type': 'staff'},
    related_name='popups',
)

# apps/menu/models.py — MenuCategory
background_image = models.ForeignKey(
    'media.MediaItem', null=True, blank=True,
    on_delete=models.PROTECT,
    limit_choices_to={'owner_type': 'staff'},
    related_name='menu_category_backgrounds',
)
```

**`Banner`** uses a `BannerImage` through model (not a direct FK) — supports a pool of images for random selection. See Page components section.

**`MenuItem`** uses a `MenuItemImage` through model — supports multiple images per item with `is_primary`. Staff manages these on the item page's Pictures tab (`/staff/menu/items/<pk>/#pictures`).

Remove the old `GalleryItem.menu_item` reverse FK entirely when `apps.gallery` is deleted.

### Upload path helper

```python
def media_upload_path(instance, filename):
    """Route uploads to the correct subdirectory by owner type."""
    if instance.owner_type == 'member':
        return f'media/submissions/{filename}'
    return f'media/library/{filename}'
```

### Management commands (`apps/media/management/commands/`)

#### `seed_media_categories`

Creates the seeded categories above. Safe to re-run (`get_or_create`). Replaces `seed_gallery_categories`.

```bash
python manage.py seed_media_categories
```

#### `import_media_files`

Replaces `import_gallery_images`. Scans `media/gallery/` (and all subdirectories) for image files. Creates a `MediaItem` record for each file not already in the database (dedup by `file` path). Sets `owner_type='staff'`, `is_published=False`, `is_approved=True`. Populates `name` from the filename — strips extension, replaces underscores/hyphens with spaces, title-cases the result. Staff renames from there.

Automatically skips `media/gallery/deleted/` — files moved there by the staff delete action are not re-imported.

```bash
python manage.py import_media_files
python manage.py import_media_files --publish   # set is_published=True immediately
python manage.py import_media_files --dir=media/gallery/burgers  # single subdir
```

The staff portal "Import from Disk" button calls this via `call_command('import_media_files')` — same pattern as the existing `GalleryImportView`.

### Public gallery (`/gallery/`)

URL, views, and templates live inside `apps/media/` — not a separate app.

```
apps/media/templates/media/
    gallery/
        index.html          # public gallery page
        partials/
            grid.html       # photo grid
            item_card.html  # single card with hover zoom + GLightbox anchor
```

**URL:** `/gallery/` with optional `?category=<slug>` filter. URL name: `media:gallery`.

**View:** `GalleryView(ListView)` — filters `MediaItem.objects.filter(is_published=True, owner_type='staff', is_approved=True)` plus category filter. `select_related('category')`. Pagination: 8 items per page (2 rows of 4).

Category tabs: all published `MediaCategory` records where `is_gallery_visible=True`. "All" tab always first.

GLightbox: same CDN and initialisation as before. For images: `href="{{ item.file.url }}"`. For videos: `href="{{ item.video_url }}"`. GLightbox auto-detects.

Hover effect: Tailwind `group` / `group-hover:scale-110 transition-transform` — no JS.

**Future member photo tab:** When member submissions are live, add a second tab section filtered by `owner_type='member', is_approved=True`. Staff and member photos are visually separated — not interleaved. Do not build this now.

### Staff portal — media section (`/staff/media/`)

All views use `StaffRequiredMixin`. The media section of the staff portal has four sub-sections accessible from the left nav:

#### 1. Library (`/staff/media/`)

Grid/list of all `MediaItem` records (`owner_type='staff'`). Each card shows:
- Thumbnail (larger than Django admin default — at least 200px wide)
- `name` field (editable inline or via edit view)
- Category badge
- Published/unpublished status toggle
- Usage count — how many banners, menu items, etc. reference this item (annotated query)
- Edit / Delete buttons

Filters: by category, by `is_published`, by `media_type`. Search by name.

Delete protection: if a `MediaItem` is referenced by any FK (`on_delete=PROTECT`), show a clear error listing what references it rather than a generic 500. Catch `ProtectedError` in the delete view.

#### 2. Upload (`/staff/media/upload/`)

Single or multi-file upload form. Fields:
- `name` — required, human-readable. For multi-file upload: staff enters a base name; files are named `{base_name} 1`, `{base_name} 2`, etc. Staff renames individually after upload.
- `category` — optional, select from `MediaCategory`
- `alt_text` — optional
- `file(s)` — `<input type="file" multiple accept="image/*,video/*">`
- `is_published` — checkbox, default unchecked

No client-side preview required for Phase 1 — keep it simple.

After upload: redirect to library with success message showing count of files uploaded.

#### 3. Import from disk (`/staff/media/import/`)

POST-only view. Calls `call_command('import_media_files')`, captures stdout, shows result as a flash message. Redirects to library. Same pattern as existing `GalleryImportView`.

Staff uses SFTP (WinSCP on Windows, Cyberduck on Mac, scp/sftp on Linux) to put files in `media/gallery/` or subdirectories on the server, then clicks "Import from Disk" in the portal. The import command scans and creates records.

#### 4. Menu item image assignment (`/staff/menu/items/<pk>/images/`) — SUPERSEDED

> Replaced 2026-11-01 by the Pictures tab of the item page (see *Menu item editing in the staff portal*,
> E3). The formset view and `item_images.html` are deleted; the URL redirects. Kept below for history.


Menu item images are managed via a dedicated page per menu item — not an inline section on the main edit form. Staff navigates here from an "Images" button/link on the menu item list row.

**Approach:** Django inline formset (`inlineformset_factory`). Standard page-based form, one Save button, redirect back to menu item list on success. No AJAX, no modal picker.

**Formset:** `inlineformset_factory(MenuItem, MenuItemImage, fields=['media_item', 'display_order', 'is_primary'], extra=1, can_delete=True)`

**`media_item` widget queryset:** Always filtered to `MediaItem.objects.filter(owner_type='staff').order_by('name')` — member submissions never appear. Display shows `MediaItem.name` (human-readable) not filename.

**Page layout:**
```
Edit Images — {menu item name}
─────────────────────────────────────
Primary  Order  Image              Delete
◉        1      [Burger Hero ▾]    □
○        2      [Burger Side ▾]    □
○        3      [Burger Close ▾]   □
─────────────────────────────────────
[+ Add another image row]
[Save]  [Cancel → back to list]
```

- Primary is a radio input — one per formset. `MenuItemImage.save()` already enforces single primary; do not re-implement in the view.
- Order is a number input.
- Delete checkbox uses Django formset standard deletion.
- If no images exist yet, formset shows one empty row (`extra=1`).

**URL:** `menu:item_images` — `/staff/menu/items/<pk>/images/`
**View:** `MenuItemImagesView` — `LoginRequiredMixin` + `is_staff` check, same auth pattern as all staff portal views.
**On save:** redirect to menu item list. On cancel link: same redirect.
**On error:** re-render formset with validation messages.

#### 5. Other model image assignment

`Banner`, `PanelSide`, `SitePopup`, `MenuCategory` all use single `MediaItem` FKs — edited directly on their existing staff portal edit forms as a standard select dropdown filtered to `owner_type='staff'`. No separate assignment page needed for single-image models.

**`BannerImage` through model** (multiple images for random selection):
Banner uses `BannerImage` through model instead of single FK. The banner edit page in the staff portal includes an inline formset for `BannerImage` records — same pattern as `MenuItemImage`. Fields: `media_item`, `display_order`, `is_active` (controls whether image is in the random pool).

View logic selects a random active banner image:
```python
image = banner.images.filter(is_active=True).order_by('?').first()
```
This runs in `get_banner()` in `apps/core/utils.py` and is passed in the context dict.

#### 6. Member submissions (`/staff/media/submissions/`) — Phase 2, do not build yet

Moderation queue for `owner_type='member'` items. Shows pending submissions (`is_approved=False, is_flagged=False`). Staff approves (sets `is_approved=True`, `is_published=True`) or rejects (sets `is_flagged=True`, sends notification email to member). Approved submissions appear in the member photo section of the public gallery.



### Migration sequence — follow this order exactly

**Step 1 — Build `apps.media` alongside `apps.gallery`.** Do not touch `apps.gallery` yet. Create `apps/media/`, define `MediaCategory` and `MediaItem` models, write migrations, `makemigrations media`, `migrate`. Commit.

**Step 2 — Seed categories.** `python manage.py seed_media_categories`. Commit.

**Step 3 — Import files.** `python manage.py import_media_files`. Verify records created. Commit.

**Step 4 — Add FK fields to consumer models.** Add `MediaItem` FKs to `Banner`, `PanelSide`, `SitePopup`, `MenuCategory`, `MenuItem`. All nullable. `makemigrations`, `migrate`. Commit.

**Step 5 — Build staff portal media section.** Library view, upload view, import view, assignment picker. Commit.

**Step 6 — Move public gallery views to `apps.media`.** Update `config/urls.py` to point `/gallery/` at `apps.media` views. Verify public gallery works. Keep `apps.gallery` urls registered temporarily as a fallback. Commit.

**Step 7 — Verify everything.** Public gallery renders. Staff portal library works. Upload works. Import works. Assignment picker works. No references to `apps.gallery` in active code paths.

**Step 8 — Delete `apps.gallery`.** Remove from `INSTALLED_APPS`, delete the app directory, remove URL registration, drop migrations. `makemigrations`, `migrate` to clean up. Commit.

**Step 9 — Remove old `GalleryItem.menu_item` FK references** from any remaining templates or views. These should already be gone after Step 6 but grep to confirm.

**Do not combine steps** — each must be independently revertable.

### Future: Ionos S3 storage

When Ionos S3 is configured, update `prod.py`. No model changes required — `ImageField`/`FileField` uses `DEFAULT_FILE_STORAGE` automatically.

```python
DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
AWS_ACCESS_KEY_ID = env('IONOS_ACCESS_KEY')
AWS_SECRET_ACCESS_KEY = env('IONOS_SECRET_KEY')
AWS_STORAGE_BUCKET_NAME = env('IONOS_BUCKET_NAME')
AWS_S3_ENDPOINT_URL = env('IONOS_S3_ENDPOINT')
AWS_S3_FILE_OVERWRITE = False
AWS_DEFAULT_ACL = 'public-read'
```

### Member photo submissions — Phase 2 (do not build yet)

When `SoHoMember` gains a Django `User` link and login capability:

- Member logs in, navigates to `/gallery/submit/`
- Uploads image(s) with optional caption
- `MediaItem` created with `owner_type='member'`, `member=FK`, `is_approved=False`, `is_published=False`
- File saved to `media/submissions/`
- Staff sees submission in `/staff/media/submissions/` moderation queue
- Approval: `is_approved=True`, `is_published=True` → appears in member photo section of public gallery
- Rejection: `is_flagged=True` → email notification to member
- Member submissions never appear in staff assignment pickers (`limit_choices_to={'owner_type': 'staff'}` on all FKs)

---

## Banner and PanelSide restructure (`apps/core/`)

### Guiding principle

`Banner` and `PanelSide` are **presentation wrappers** — they control how content looks (colors, images, layout) but not what it says. Content lives in `ContentGroup` → `ContentSlot` → `ContentBlock`. The same `ContentGroup` can be assigned to a banner, a panel, or both simultaneously. No content duplication ever.

### Decision log

- `Banner.as_context()` is removed entirely — do not re-implement it. Templates access content directly via `banner.content_group.all_slots`.
- `Banner.title` and `Banner.content` text fields are removed — content moves to `ContentGroup`.
- `PanelSide` `mode`, `title`, `body`, `button_*` fields are removed — content moves to `ContentGroup`.
- Colors (`bg_color`, `text_color`) stay on `Banner` and `PanelSide` — presentation, not content. `ContentGroup` is color-agnostic so it can be reused across surfaces with different color schemes.
- `Banner` uses `BannerImage` through model for random image selection — unchanged from current spec.
- `PanelSide.component` field controls what each side renders: `content` (uses ContentGroup), `map` (renders Google Maps embed from `SiteSettings`), or `image` (full-bleed MediaItem).
- Google Maps embed URL lives in `SiteSettings` — not in ContentGroup, not in ContentBlock. The map is infrastructure, not content.
- Clean break on data — existing `Banner` and `PanelSide` records are rebuilt in admin under the new architecture. No data migration needed.
- `get_banner(slug)` and `get_panel_side(slug)` in `apps/core/utils.py` are updated to return the model instance directly (or None) rather than a context dict. Views pass the instance to templates. Templates access fields and ContentGroup directly.

### `Banner` model

Remove: `title`, `content` (text fields)
Keep: `slug`, `label`, `bg_color`, `text_color`, `image_opacity`, `image_only`, `is_active`
Add: `content_group` FK

```python
class Banner(TimeStampedModel):
    slug = models.SlugField(max_length=100, unique=True)
    label = models.CharField(max_length=200)

    content_group = models.ForeignKey(
        'content.ContentGroup',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='banners',
        help_text="Content group supplying title, body, and button slots for this banner.",
    )

    bg_color = models.CharField(max_length=50, choices=BANNER_COLOR_CHOICES, default='bg-primary')
    text_color = models.CharField(max_length=50, choices=BANNER_COLOR_CHOICES, default='text-primary')
    image_opacity = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal('0.40'))
    image_only = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    # BannerImage through model handles images (multiple, random selection)
    # Access via: banner.images.filter(is_active=True).order_by('?').first()
```

### `BannerImage` through model (unchanged)

```python
class BannerImage(TimeStampedModel):
    banner = models.ForeignKey(Banner, on_delete=models.CASCADE, related_name='images')
    media_item = models.ForeignKey(
        'media.MediaItem', on_delete=models.PROTECT,
        limit_choices_to={'owner_type': 'staff'}
    )
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order']
        unique_together = [('banner', 'media_item')]
```

### `PanelSide` model

Remove: `mode`, `title`, `body`, `button_label`, `button_url`, `button_bg_color`, `button_text_color`, `image` (direct FK)
Keep: `slug`, `label`, `side`, `bg_color`, `text_color`, `is_active`
Add: `component`, `content_group`, `image` (FK → MediaItem, for component='image')

```python
class PanelSide(TimeStampedModel):

    class Component(models.TextChoices):
        CONTENT = 'content', 'Content (uses ContentGroup)'
        MAP     = 'map',     'Google Maps Embed'
        IMAGE   = 'image',   'Full-bleed Image'

    class Side(models.TextChoices):
        LEFT  = 'left',  'Left'
        RIGHT = 'right', 'Right'

    slug  = models.SlugField(max_length=100, unique=True)
    label = models.CharField(max_length=200)
    side  = models.CharField(max_length=10, choices=Side.choices, default=Side.LEFT)

    component = models.CharField(
        max_length=20,
        choices=Component.choices,
        default=Component.CONTENT,
        help_text="What this panel side renders.",
    )

    # Used when component='content'
    content_group = models.ForeignKey(
        'content.ContentGroup',
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='panel_sides',
        help_text="Content group for this panel side. Only used when component is Content.",
    )

    # Used when component='image'
    image = models.ForeignKey(
        'media.MediaItem',
        null=True, blank=True,
        on_delete=models.PROTECT,
        limit_choices_to={'owner_type': 'staff'},
        related_name='panel_sides',
        help_text="Full-bleed image. Only used when component is Image.",
    )

    # Presentation — applies to all component types
    bg_color   = models.CharField(max_length=50, choices=BANNER_COLOR_CHOICES, default='bg-primary')
    text_color = models.CharField(max_length=50, choices=BANNER_COLOR_CHOICES, default='text-primary')
    is_active  = models.BooleanField(default=True)
```

### `get_banner()` and `get_panel_side()` in `apps/core/utils.py`

Updated to return the model instance directly, not a context dict.

```python
def get_banner(slug: str) -> Banner | None:
    return (
        Banner.objects
        .filter(slug=slug, is_active=True)
        .select_related('content_group')
        .prefetch_related('content_group__slots__blocks', 'images__media_item')
        .first()
    )

def get_panel_side(slug: str) -> PanelSide | None:
    return (
        PanelSide.objects
        .filter(slug=slug, is_active=True)
        .select_related('content_group', 'image')
        .prefetch_related('content_group__slots__blocks')
        .first()
    )
```

Views pass the instance to context:
```python
context['hero_banner'] = get_banner('hero')
context['left_panel'] = get_panel_side('home-events-image')
context['right_panel'] = get_panel_side('home-events-text')
```

### Template pattern — `banner_full.html`

Slots render in `order` sequence via `all_slots`. Each slot's `component_type` determines how it renders. Colors come from banner fields, not ContentGroup.

```django
{% if banner %}
<section style="background-color: var(--color-{{ banner.bg_color }}); position:relative;">

  {# Background image — random from BannerImage pool #}
  {% with img=banner.images.filter_active_random %}
    {% if img %}
    <div class="absolute inset-0">
      <img src="{{ img.media_item.file.url }}"
           alt="{{ img.media_item.alt_text }}"
           class="w-full h-full object-cover"
           style="opacity: {{ banner.image_opacity }};">
    </div>
    {% endif %}
  {% endwith %}

  <div class="relative z-10 max-w-7xl mx-auto px-6 py-12
              {% if banner.image_only %}sr-only{% endif %}">

    {% if banner.content_group %}
      {% for slot in banner.content_group.all_slots %}
        {% with block=slot.get_active_block %}
          {% if block %}
            {% if slot.component_type == 'title' %}
              <h1 style="color: var(--color-{{ banner.text_color }});">
                {{ block.body|safe }}
              </h1>
            {% elif slot.component_type == 'subtitle' %}
              <p class="text-lg" style="color: var(--color-{{ banner.text_color }});">
                {{ block.body|safe }}
              </p>
            {% elif slot.component_type == 'body' %}
              <div class="prose" style="color: var(--color-{{ banner.text_color }});">
                {{ block.body|safe }}
              </div>
            {% elif slot.component_type == 'button' %}
              {% if block.button_label %}
                {% if block.button_url == '#open-contact' %}
                  <button @click="$dispatch('open-contact')" class="btn btn-primary">
                    {{ block.button_label }}
                  </button>
                {% elif block.button_url == '#open-reserve' %}
                  <button @click="$dispatch('open-reserve')" class="btn btn-primary">
                    {{ block.button_label }}
                  </button>
                {% else %}
                  <a href="{{ block.button_url }}" class="btn btn-primary">
                    {{ block.button_label }}
                  </a>
                {% endif %}
              {% endif %}
            {% endif %}
          {% endif %}
        {% endwith %}
      {% endfor %}
    {% endif %}

  </div>
</section>
{% endif %}
```

Note: `banner.images.filter_active_random` — add a model method or manager method on `BannerImage` to avoid calling `.filter().order_by('?').first()` in the template. Put the random selection in `get_banner()` and pass `image` separately in context, or add a `@property` on `Banner`:

```python
@property
def random_image(self):
    return self.images.filter(is_active=True).order_by('?').first()
```

### Template pattern — `50_50.html`

Two `PanelSide` instances passed as `left_panel` and `right_panel`. Each renders based on its `component` field.

```django
{% if left_panel or right_panel %}
<section class="grid md:grid-cols-2">

  {# Left panel #}
  {% if left_panel %}
  <div style="background-color: var(--color-{{ left_panel.bg_color }});">
    {% include "core/components/_panel_side.html" with panel=left_panel %}
  </div>
  {% endif %}

  {# Right panel #}
  {% if right_panel %}
  <div style="background-color: var(--color-{{ right_panel.bg_color }});">
    {% include "core/components/_panel_side.html" with panel=right_panel %}
  </div>
  {% endif %}

</section>
{% endif %}
```

### Template pattern — `_panel_side.html` partial

```django
{% if panel.component == 'content' and panel.content_group %}

  <div style="display:flex;align-items:center;padding:3rem 2.5rem;">
    <div style="max-width:28rem;">
      {% for slot in panel.content_group.all_slots %}
        {% with block=slot.get_active_block %}
          {% if block %}
            {% if slot.component_type == 'title' %}
              <h2 style="color: var(--color-{{ panel.text_color }});">{{ block.body|safe }}</h2>
            {% elif slot.component_type == 'subtitle' %}
              <p style="color: var(--color-{{ panel.text_color }});">{{ block.body|safe }}</p>
            {% elif slot.component_type == 'body' %}
              <div class="prose" style="color: var(--color-{{ panel.text_color }});">
                {{ block.body|safe }}
              </div>
            {% elif slot.component_type == 'button' %}
              {% if block.button_label %}
                {% if block.button_url == '#open-contact' %}
                  <button @click="$dispatch('open-contact')" class="btn btn-primary mt-4">
                    {{ block.button_label }}
                  </button>
                {% else %}
                  <a href="{{ block.button_url }}" class="btn btn-primary mt-4">
                    {{ block.button_label }}
                  </a>
                {% endif %}
              {% endif %}
            {% endif %}
          {% endif %}
        {% endwith %}
      {% endfor %}
    </div>
  </div>

{% elif panel.component == 'map' %}

  {# Google Maps embed — URL from SiteSettings, not ContentGroup #}
  <div class="relative w-full" style="min-height:24rem;">
    <iframe
      src="{{ site_settings.map_embed_url }}"
      class="absolute inset-0 w-full h-full border-0"
      allowfullscreen loading="lazy"
      referrerpolicy="no-referrer-when-downgrade">
    </iframe>
    {% if site_settings.map_directions_url %}
    <a href="{{ site_settings.map_directions_url }}"
       target="_blank" rel="noopener"
       class="absolute top-4 left-4 z-10 btn btn-primary">
      &#10148; Get Directions
    </a>
    {% endif %}
  </div>

{% elif panel.component == 'image' and panel.image %}

  <div class="relative w-full h-full" style="min-height:24rem;">
    <img src="{{ panel.image.file.url }}"
         alt="{{ panel.image.alt_text }}"
         class="absolute inset-0 w-full h-full object-cover">
  </div>

{% endif %}
```

### `SiteSettings` additions

The map component pulls embed URL from `SiteSettings` — add these fields if not already present:

```python
map_embed_url = models.URLField(blank=True, help_text="Google Maps embed URL for the map panel component.")
map_directions_url = models.URLField(blank=True, help_text="Google Maps directions URL.")
```

`site_settings` is already injected into every template via context processor — no view changes needed to access these.

### Content system note — `button_url` sentinel values

Button slots in ContentBlocks use sentinel URL values to trigger Alpine modals:
- `#open-contact` → dispatches `open-contact` window event
- `#open-reserve` → dispatches `open-reserve` window event (add more as needed)

Document these in the `button_url` field help text in `ContentBlock`. Templates check for sentinel values before rendering as a standard `<a>` tag.

### Migration sequence — clean break

**Step 1 — Add new fields.** Add `content_group` FK to `Banner`. Add `component`, `content_group`, `image` FK to `PanelSide`. All nullable. `makemigrations`, `migrate`. Commit.

**Step 2 — Update `get_banner()` and `get_panel_side()`** in `apps/core/utils.py` to return model instances with prefetch. Update all views that call these to pass instances not dicts. Commit.

**Step 3 — Update templates.** Replace `banner_full.html` and `50_50.html` with slot-based patterns above. Add `_panel_side.html` partial. Remove all references to `banner.title`, `banner.content`, `panel.mode`, `panel.title`, `panel.body` etc. Grep before editing. Commit.

**Step 4 — Add `SiteSettings.map_embed_url` and `map_directions_url`** if not present. Update the about page contact section to use `panel.component == 'map'` pattern. Commit.

**Step 5 — Remove `as_context()`.** Grep entire codebase for `as_context` calls. Remove the method from `Banner` and `PanelSide`. Fix any remaining callers. Commit.

**Step 6 — Remove old fields.** Remove `Banner.title`, `Banner.content`. Remove `PanelSide.mode`, `PanelSide.title`, `PanelSide.body`, `PanelSide.button_*`. `makemigrations`, `migrate`. Commit.

**Step 7 — Rebuild content in admin.** Create `ContentGroup` records for each banner and panel. Add slots in desired order. Add ContentBlocks with copy. Assign ContentGroups to Banner and PanelSide records.

**Do not combine steps** — each must be independently revertable.

---

## Bookings app (`apps/bookings/`) — PLANNED, NOT YET BUILT

Do not build this app yet. This section documents the intended architecture so future Claude Code sessions have full context.

### Purpose

Private events that happen *at* the restaurant — not events that happen *to* it. A Pirates game affects operations (menu mode, staffing). A private birthday party is a customer relationship with a full planning lifecycle. These are fundamentally different concerns and live in different apps.

`apps.bookings` owns the customer-facing private event lifecycle. `apps.events` stays lean and operational.

### Relationship to existing apps

- **Replaces `EventInquiry` in `apps.core`** — when built, migrate `EventInquiry` data into `Booking` and remove `EventInquiry` from `apps.core`. This cleans up `apps.core` as a side effect.
- **Connects to `apps.events`** — a confirmed booking optionally creates an `EventDay`. `EventDay` gets an optional `OneToOneField` back to `Booking` so staff can navigate between operational calendar and booking detail.
- **Uses `apps.menu`** — each booking can have a custom `Menu` (type `promo`, role `none`) built specifically for that event. No new menu infrastructure needed.
- **Uses `EMAIL_BACKEND`** — all outbound emails go through the same Django email backend as newsletters and member notifications. No new email infrastructure.

### Booking lifecycle

```
new → contacted → planning → confirmed → completed → cancelled
```

Each status transition auto-creates a `BookingAuditEntry`. Some transitions suggest a templated email in the staff portal — staff always reviews before sending.

### Planned models

#### `Booking`
| Field | Type | Notes |
|-------|------|-------|
| `status` | CharField choices | `new` / `contacted` / `planning` / `confirmed` / `completed` / `cancelled` |
| `customer_name` | CharField | |
| `customer_email` | EmailField | |
| `customer_phone` | CharField | |
| `preferred_contact` | CharField | `email` / `phone` |
| `event_type` | CharField | `private_party` / `corporate` / `birthday` / `rehearsal_dinner` / `other` |
| `event_date` | DateField(null=True) | |
| `guest_count` | PositiveIntegerField(null=True) | |
| `message` | TextField | Original inquiry text |
| `internal_notes` | TextField(blank=True) | Staff-only notes |
| `assigned_to` | FK → User (null=True) | Staff member owning this booking |
| `event_day` | OneToOneField → `events.EventDay` (null=True) | Created when booking is confirmed |
| `event_menu` | FK → `menu.Menu` (null=True) | Custom menu for this event |
| `member` | FK → `members.SoHoMember` (null=True) | If the customer is a known member |

#### `BookingMessage`
| Field | Type | Notes |
|-------|------|-------|
| `booking` | FK → Booking | |
| `direction` | CharField | `inbound` / `outbound` |
| `subject` | CharField | |
| `body` | CKEditor5Field | |
| `sent_by` | FK → User (null=True) | Null for inbound messages |
| `sent_at` | DateTimeField(null=True) | Null = draft |
| `is_draft` | BooleanField(default=True) | |

#### `BookingAuditEntry`
| Field | Type | Notes |
|-------|------|-------|
| `booking` | FK → Booking | |
| `user` | FK → User | Staff member who triggered the action |
| `action` | CharField | E.g. "Status changed to confirmed", "Menu assigned", "Email sent to customer" |
| `detail` | TextField(blank=True) | Additional context |

#### `MessageTemplate`
| Field | Type | Notes |
|-------|------|-------|
| `name` | CharField | E.g. "Initial inquiry response" |
| `template_type` | CharField | `inquiry_response` / `confirmation` / `reminder` / `followup` |
| `subject` | CharField | Supports tokens: `{{customer_name}}`, `{{event_date}}`, `{{guest_count}}` |
| `body` | CKEditor5Field | Same tokens available |

### Staff portal integration

When built, `apps.bookings` adds a Bookings section to the staff portal left nav with:
- Booking list filtered by status (new / active / upcoming / past)
- Booking detail — full communication thread, audit trail, menu assignment, status controls
- Compose message — pick template, edit, preview, send
- Message templates — CRUD for reusable templates

### What NOT to build in `apps.bookings`

- Payment processing — out of scope
- Online booking form for customers (Phase 1 is staff-created from inquiry; customer-facing booking form is a future phase)
- Calendar UI — the `apps.events` calendar handles operational display; bookings appear there via the `EventDay` link

---

## Template cleanup — page templates (`about.html`, `home.html`)

### Context

Both page templates accumulated inline color styles as features were added. This section documents the cleanup work to bring them into compliance with the design system enforcement rule above. All color logic must live in component templates, not page templates.

### Three new partials to create

#### `content_section.html`

Location: `templates/core/components/content_section.html`

A simple reusable partial for content-driven page sections that need a background color but no database record. Parameter-driven — the caller passes `bg` and `text` color slug choices directly. Renders `ContentGroup.all_slots` in order, handling title, subtitle, body, and button component types.

```django
{# Usage #}
{% include "core/components/content_section.html" with group=about_mission bg="bg-secondary" text="text-secondary" %}
{% include "core/components/content_section.html" with group=about_vision bg="bg-primary" text="text-primary" %}
{% include "core/components/content_section.html" with group=about_values bg="bg-secondary" text="text-secondary" %}
```

Template structure:
```django
{% if group %}
<section class="w-full" style="background-color: var(--color-{{ bg|default:'bg-primary' }});">
  <div class="max-w-3xl mx-auto px-6 py-12">
    {% for slot in group.all_slots %}
      {% with block=slot.get_active_block %}
        {% if block %}
          {% if slot.component_type == 'title' %}
            <h2 class="text-3xl font-bold mb-4"
                style="color: var(--color-{{ text|default:'text-primary' }});">
              {{ block.body|safe }}
            </h2>
          {% elif slot.component_type == 'subtitle' %}
            <p class="text-xl mb-4"
               style="color: var(--color-{{ text|default:'text-primary' }});">
              {{ block.body|safe }}
            </p>
          {% elif slot.component_type == 'body' %}
            <div class="prose max-w-none mb-6"
                 style="color: var(--color-{{ text|default:'text-primary' }});">
              {{ block.body|safe }}
            </div>
          {% elif slot.component_type == 'button' %}
            {% if block.button_label %}
              {% if block.button_url == '#open-contact' %}
                <button @click="$dispatch('open-contact')" class="btn btn-primary mt-2">
                  {{ block.button_label }}
                </button>
              {% else %}
                <a href="{{ block.button_url }}" class="btn btn-primary mt-2">
                  {{ block.button_label }}
                </a>
              {% endif %}
            {% endif %}
          {% endif %}
        {% endif %}
      {% endwith %}
    {% endfor %}
  </div>
</section>
{% endif %}
```

**When to use `content_section.html` vs `db_banner_full.html`:**
- `content_section.html` — no database record needed, colors fixed by developer, simple content only, no background images
- `db_banner_full.html` — has a `Banner` record, staff controls colors via portal/admin, may have background images

#### `promo_grid.html`

Location: `templates/menu/partials/promo_grid.html`

Extracts the promo slot rendering logic from `home.html`. Currently duplicated identically for slot 1 and slot 2 — approximately 40 lines of color logic repeated. This partial eliminates the duplication and owns all color styling for promo sections.

```django
{# Usage #}
{% include "menu/partials/promo_grid.html" with promo=promo_slot_1 grid=promo_slot_1_grid %}
{% include "menu/partials/promo_grid.html" with promo=promo_slot_2 grid=promo_slot_2_grid %}
```

Template receives `promo` (a `Menu` instance with `resolve_colors()`) and `grid` (the grouped item assignments). All `style=` color attributes referencing `promo-primary`, `promo-accent`, `promo-text`, `promo-bg` move inside this partial. The `home.html` promo sections become two identical one-line includes.

#### `reviews_section.html`

Location: `templates/core/components/reviews_section.html`

Extracts the reviews display section from `home.html`. Owns the section wrapper background color, heading styles (`color: var(--color-text-accent)`, `color: var(--color-text-heading)`), card grid, and "Read All Reviews" link.

```django
{# Usage #}
{% include "core/components/reviews_section.html" with reviews=featured_reviews %}
```

### `about.html` changes

After the Banner/PanelSide restructure is complete:

1. **Banner section** — replace the hand-rolled `<section>` with `{% include "core/components/db_banner_full.html" with banner=about_banner %}`. Remove the inline `background-color`, `color` on h1, and inline-styled button entirely.

2. **Mission section** — replace with `{% include "core/components/content_section.html" with group=about_mission bg="bg-secondary" text="text-secondary" %}`

3. **Vision section** — replace with `{% include "core/components/content_section.html" with group=about_vision bg="bg-primary" text="text-primary" %}`

4. **Values section** — replace with `{% include "core/components/content_section.html" with group=about_values bg="bg-secondary" text="text-secondary" %}`

5. **Info + Map 50/50** — replace the hand-rolled grid with `{% include "core/components/50_50.html" with left=about_info_panel right=about_map_panel %}`. The left `PanelSide` (`about_info_panel`) has `component='content'` pointing at the `about_info` ContentGroup. The right `PanelSide` (`about_map_panel`) has `component='map'`. Remove all inline color styles from this section — `50_50.html` and `_panel_side.html` own them. Keep `id="contact"` and `scroll-margin-top: 64px` on the outer section — these are structural, not color.

6. **Bottom banner** — already correct, no change needed.

**After cleanup, `about.html` should have zero `background-color` or `color:` style references.** Run the grep check before committing:
```bash
grep -n "background-color\|color:" templates/about.html
```
Expected result: zero matches.

### `home.html` changes

1. **Reservations bar** — keep as-is. Add a comment: `{# intentional — fixed UI element, not content-driven #}`. This is the one documented exception to the no-inline-color rule.

2. **Promo slot 1** — replace the entire `{% if promo_slot_1 %}...{% endif %}` block (~20 lines) with `{% include "menu/partials/promo_grid.html" with promo=promo_slot_1 grid=promo_slot_1_grid %}`

3. **Promo slot 2** — same: replace with `{% include "menu/partials/promo_grid.html" with promo=promo_slot_2 grid=promo_slot_2_grid %}`

4. **Reviews section** — replace the entire `{% if featured_reviews %}...{% endif %}` block with `{% include "core/components/reviews_section.html" with reviews=featured_reviews %}`

5. **Everything else** — hero, catering 50/50, middle banner — already correct, no changes.

**After cleanup, `home.html` should have zero `background-color` or `color:` style references outside the documented reservations bar exception.** Run the grep check:
```bash
grep -n "background-color\|color:" templates/home.html
```
Expected result: one match only — the reservations bar `bg-[var(--color-bg-secondary)]`.

### Execution order — do Banner/PanelSide restructure first

This template cleanup depends on the Banner/PanelSide restructure being complete because:
- `about.html` banner section needs `db_banner_full.html` to be slot-based (already done)
- `about.html` 50/50 section needs `PanelSide.component` field to exist
- `_panel_side.html` needs to handle `component='content'` and `component='map'`

**Do not start this template cleanup until the Banner/PanelSide restructure migration sequence is complete and verified.**

---

## Banner and PanelSide legacy field cleanup

### Context

The audit script (`audit_legacy.py`) identified legacy fields still in use across 7 files. Live data exists in those fields and must be migrated to ContentGroups before the fields can be dropped. This is a two-phase operation.

### Live data inventory (from database check)

| Model | Field | Count | Action |
|-------|-------|-------|--------|
| Banner | title | 3 records | Migrate to ContentGroup title slot |
| Banner | content | 1 record | Migrate to ContentGroup body slot |
| BannerButton | (model) | 4 records | Migrate to ContentGroup button slots |
| PanelSide | title | 4 records | Migrate to ContentGroup title slot |
| PanelSide | button_label | 3 records | Migrate to ContentGroup button slots |

### Phase 1 — Data migration management command

Create `apps/core/management/commands/migrate_legacy_banner_content.py`

The command migrates all legacy field data into the ContentGroup system. Safe to re-run (uses get_or_create). Run in development first, verify in admin, then run on production.

Logic:

```python
# For each Banner with title or content or buttons:
#   1. Get or create a ContentGroup named after the banner slug
#   2. Get or create a title ContentSlot (order=1) if title exists
#      → Get or create a ContentBlock with body=banner.title, is_active=True
#   3. Get or create a body ContentSlot (order=2) if content exists
#      → Get or create a ContentBlock with body=banner.content, is_active=True
#   4. For each BannerButton on this banner (ordered by order):
#      → Get or create a button ContentSlot (order=10+button.order)
#      → Get or create a ContentBlock with button_label=btn.label,
#        button_url=btn.href, is_active=True
#   5. Assign content_group to the Banner if not already set
#
# For each PanelSide with title or button_label:
#   1. Get or create a ContentGroup named after the panel slug
#   2. Get or create a title ContentSlot (order=1) if title exists
#      → Get or create a ContentBlock with body=panel.title, is_active=True
#   3. If content_slot FK exists, get its active block body → body ContentSlot (order=2)
#   4. If button_label and button_href exist:
#      → Get or create a button ContentSlot (order=3)
#      → Get or create a ContentBlock with button_label=panel.button_label,
#        button_url=panel.button_href, is_active=True
#   5. Assign content_group to the PanelSide if not already set
```

Command output must clearly show:
- Which banners/panels were processed
- Which ContentGroups were created vs already existed
- Which slots and blocks were created
- A final count: X banners migrated, Y panels migrated

Usage:
```bash
python manage.py migrate_legacy_banner_content
python manage.py migrate_legacy_banner_content --dry-run  # show what would happen without saving
```

### Phase 2 — Remove legacy fields (only after Phase 1 verified)

**Do not start Phase 2 until:**
1. Phase 1 command has run successfully
2. Admin/portal review confirms all ContentGroups are correct
3. Site renders correctly with content_group-based templates

**Files to update in order:**

1. `templates/core/components/db_banner_full.html` — remove the entire `{% else %}` legacy block (title, content, buttons fallback). Only the `{% if banner.content_group %}` branch remains.

2. `templates/core/components/banner_full.html` — this template uses only legacy fields (`banner.title`, `banner.content`, `render_button`). Assess whether it is still used anywhere. If not used, delete it. If used, rewrite to use `banner.content_group.all_slots` pattern matching `db_banner_full.html`.

3. `templates/core/components/hero_with_promos.html` — remove the `{% else %}` legacy block (hero_banner.title, hero_banner.content fallback).

4. `templates/core/components/_panel_side.html` — remove: `panel.title` block, `panel.content_slot` block, `panel.button_label`/`panel.button_href` block.

5. `apps/core/models.py`:
   - Remove `Banner.title` field
   - Remove `Banner.content` field
   - Remove `Banner.as_context()` method
   - Remove `BannerButton` model entirely
   - Remove `PanelSide.title` field
   - Remove `PanelSide.button_label` field
   - Remove `PanelSide.button_href` field
   - Remove `PanelSide.button_bg_color` field
   - Remove `PanelSide.button_text_color` field
   - Remove `PanelSide.content_slot` FK field
   - Remove `PanelSide.mode` field
   - Remove `PANEL_MODE_CHOICES` list
   - Remove `PanelSide.as_dict()` method
   - Keep: `PanelSide.component`, `content_group`, `image`, `bg_color`, `text_color`, `horizontal_align`, `vertical_align`, `image_fallback_url`, `image_alt`, `is_active`

6. `apps/core/admin.py` — remove `BannerButtonInline`, remove `BannerButton` from imports and `BannerAdmin.inlines`.

7. `apps/core/management/commands/load_banners.py` — remove `BannerButton` import and all `BannerButton.objects.get_or_create` calls.

8. `makemigrations` — review migration before running. It will drop columns and the BannerButton table. Flag any data loss warnings.

9. `migrate`

10. Run grep verification:
```bash
grep -rn "banner\.title\|banner\.content\|BannerButton\|as_context\|panel\.title\|panel\.button_label\|panel\.mode\|as_dict\|content_slot\|PANEL_MODE_CHOICES\|full_img" \
  --include="*.py" --include="*.html" \
  --exclude-dir={migrations,.venv,__pycache__} .
```
Expected: zero matches (excluding audit_legacy.py itself).

### render_button template tag

`render_button` in `ui_tags.py` is still valid — it renders button dicts passed from views. Do NOT remove it. The legacy usage is `BannerButton.as_dict()` feeding it, which goes away. The tag itself stays for any view that constructs button dicts manually.

---

## Menu enhancements (`apps/menu/`)

### `Menu.display_name` field

Add to `Menu` model in `apps/menu/models.py`:

```python
display_name = models.CharField(
    max_length=200,
    blank=True,
    help_text=(
        "Public-facing name shown on the menu page and nav. "
        "Leave blank to use the internal name field. "
        "Use for seasonal or time-sensitive labels e.g. 'Summer Cocktails' or 'Week of May 25 Specials'."
    )
)
```

Template usage — always use `display_name` for public-facing menu titles, falling back to `name`:

```django
{{ menu.display_name|default:menu.name }}
```

Three states:
- `display_name = "Summer Cocktails"` → shows "Summer Cocktails"
- `display_name = ""` (blank) → falls back to `menu.name`
- Weekly specials: `display_name = "Week of May 25 Specials"` → shows the week label

`name` is the internal admin/staff identifier and never changes. `display_name` is the public-facing label staff update freely.

Requires a migration. Safe addition — all existing records get `display_name=''`, no visible change until staff populate it.

---

### `MenuCategory.display_name` field

Add to `MenuCategory` model:

```python
display_name = models.CharField(
    max_length=100,
    blank=True,
    help_text=(
        "Public-facing name shown on the menu page. "
        "Leave blank to hide the category header entirely. "
        "Use for time-sensitive labels e.g. 'Week of May 25'."
    )
)
```

Template usage — always use `display_name` for public-facing category headers, never `name`:

```django
{% if category.display_name %}
    <h3 class="menu-category-header">{{ category.display_name }}</h3>
{% endif %}
```

Three states with one field:
- `display_name = "Burgers"` → shows "Burgers"
- `display_name = "Week of May 25"` → shows that instead of the internal name
- `display_name = ""` (blank) → no header rendered at all

`name` is the internal admin/staff label and never changes. `display_name` is what visitors see and can be updated freely.

Requires a migration. Safe addition — all existing records get `display_name=''`, no visible change on the public site until staff populate it.

---

### Weekly specials (`menu_type='weekly_specials'`)

#### Decision log

- `menu_type='weekly_specials'`, `role='none'`. Type describes content (rotating, time-sensitive). Role not needed — views find current specials by type + date range.
- Uses full existing menu hierarchy: `Menu` → `MenuCategoryAssignment` → `MenuCategory` → `MenuItemCategoryAssignment` → `MenuItem`. No new models needed.
- Categories within specials use `display_name` for public headers (e.g. "Entrees", "Dirty Sodas"). Leave blank where no header is wanted.
- Items come from three sources — all handled by the existing `MenuItem` library:
  - New items — created fresh, assigned to this week's specials
  - Featured existing items — assigned from library with optional `override_price`
  - Rotating items — a pool of `MenuItem` records reused week to week
- `override_price` on `MenuItemCategoryAssignment` handles price differences from the regular menu.
- Auto-hides when `valid_until` is in the past — staff must set new dates to publish next week's specials. Intentional friction prevents stale specials showing.
- Staff portal freshness indicator — passive reminder when specials haven't been updated.
- Nav link only appears when a current valid specials menu exists — context processor driven.

#### `Menu` model additions

Add to `menu_type` choices:

```python
('weekly_specials', 'Weekly Features'),
```

Add fields (nullable — no behaviour change for existing menus):

```python
valid_from = models.DateField(
    null=True, blank=True,
    help_text="First day this specials menu is valid. Leave blank for non-specials menus."
)
valid_until = models.DateField(
    null=True, blank=True,
    help_text="Last day this specials menu is valid. Menu auto-hides after this date."
)
```

Add classmethod:

```python
@classmethod
def get_current_specials(cls):
    from django.utils import timezone
    today = timezone.localdate()
    return cls.objects.filter(
        menu_type='weekly_specials',
        is_published=True,
        valid_from__lte=today,
        valid_until__gte=today,
    ).first()
```

#### Context processor

Add to `apps/core/context_processors.py` so `current_specials` is available on every page:

```python
from apps.menu.models import Menu
context['current_specials'] = Menu.get_current_specials()
```

Nav template:
```django
{% if current_specials %}
    <a href="{% url 'menu:weekly_specials' %}" class="nav-dropdown__link">
        Limited Time Features
    </a>
{% endif %}
```

#### Staff portal freshness indicator

On the staff portal menu list, weekly specials menus show a badge based on `updated_at`:

```python
days_since = (timezone.now() - menu.updated_at).days
# green  = <= 7 days
# amber  = 8-14 days
# red    = 15+ days
```

Use existing badge/pill CSS. No new styles needed.

#### View and URL

```python
# apps/menu/urls.py
path('specials/', WeeklySpecialsView.as_view(), name='weekly_specials'),
```

View fetches `Menu.get_current_specials()`. If None — renders a "check back soon" template. If found — passes menu and prefetched categories/items to `menu/weekly_specials.html`.

#### Homepage integration

`current_specials` is already in context via context processor. Homepage includes:

```django
{% if current_specials %}
    {% include "menu/partials/specials_homepage_widget.html" with menu=current_specials %}
{% endif %}
```

`specials_homepage_widget.html` — shows specials menu name, date range ("Week of May 25 – May 31"), category list preview, and "See Full Specials Menu" link.

#### Staff workflow — updating weekly specials

Each week:
1. Open the weekly specials `Menu` record in the staff portal
2. Update `valid_from` and `valid_until` to the new week's dates
3. Remove last week's `MenuItemCategoryAssignment` records
4. Add this week's items from the `MenuItem` library (or create new ones)
5. Update `display_name` on categories if the label changes
6. Save — goes live automatically when `valid_from` is reached

**Future enhancement (post-launch):** Staff portal weekly specials editor with side-by-side "current specials" and "item library" for fast assignment.

#### Migration sequence

1. Add `display_name` to `Menu` — `makemigrations`, `migrate`. Commit.
2. Add `display_name` to `MenuCategory` and `MenuSubCategory` — `makemigrations`, `migrate`. Commit.
3. Add `weekly_specials` choice and `valid_from`/`valid_until` to `Menu` — combine with step 1 if not yet migrated, otherwise separate migration. `makemigrations`, `migrate`. Commit.
3. Add `get_current_specials()` classmethod. Commit.
4. Update context processor. Commit.
5. Add `WeeklySpecialsView` and URL. Commit.
6. Create `weekly_specials.html` and `specials_homepage_widget.html`. Commit.
7. Update nav to show specials link conditionally. Commit.
8. Update homepage to include specials widget. Commit.
9. Add freshness indicator to staff portal menu list. Commit.
10. Update all public menu category templates to use `display_name` not `name`. Commit.

Do not combine steps. Template changes (6–10) need no migrations and can be done in any order after 1–5 are deployed.

---

## Staff portal phasing (`apps/staff/`)

### Current state (Phase 1)

The staff portal dashboard is built and functional. Do not add features beyond what is already there until Phase 3 planning is complete. The current portal is sufficient for launch.

**What is already built — do not remove or modify without explicit instruction:**
- Dashboard with stat cards (menu mode, subscribers, draft newsletters, unpublished photos, popup status, new inquiries)
- Today's Events and Upcoming Events panels
- Menu Status panel with weekly specials freshness indicator and promo menu status
- Operations nav section: Menu Mode, Events, Menus, Categories, Menu Items
- Content nav section: Inquiries, Media Library, Newsletter, Popups, Reviews
- Tools nav section: Analytics (external link), View Site (external link)
- **Django admin link — visible to superusers only.** This link appears in the Tools section (or similar) and is conditionally rendered based on `request.user.is_superuser`. DO NOT REMOVE THIS LINK. It is intentional and required for superuser workflow. If you find this link in the template, leave it exactly as-is.

### Access tiers

**Tier 1 — Manager/Owner**
- Full portal access
- Can change menu mode, manage events, upload media, send newsletters, manage inquiries
- Can import/export the menu as CSV (`/staff/import/`) — James, 2026-10-21
- Can edit menu items (details, sizes, add-ons, pictures) in the portal — James, 2026-11-01 (built — see *Menu item editing in the staff portal*)
- Cannot access SiteSettings, user management, or anything on the superuser-only list

**Tier 2 — General Staff**
- Read-only portal access
- Dashboard view — events, menu mode, status indicators
- Cannot make changes
- Nav items hidden by tier where not applicable

**Superuser**
- Full Django admin access
- Staff portal access (all tiers)
- Django admin link visible in portal Tools section

### Phase 2 — Portal + scoped Django admin (post-launch, after training)

Staff get one login, two interfaces. The rule:

> **Portal** — day-to-day operational tasks (events, specials, gallery, inquiries, newsletter)
> **Django admin** — content and configuration that changes infrequently (menu items, banners, page content, popups)

**Django admin access to grant to Tier 1 staff in Phase 2:**
- `EventDay` — add, change, view
- `Menu` (weekly_specials type only) — change, view
- `GalleryItem` / `MediaItem` — change, view (publish/unpublish)
- `Newsletter` — add, change, view
- `ContentBlock` — change, view (for page copy updates)
- `SitePopup` — change, view

**Django admin access that stays superuser-only — never delegate:**
- `SiteSettings` — one wrong field breaks the site
- `User` / auth — security
- `Banner` / `PanelSide` — layout-breaking if misconfigured
- `ColorScheme` / `PromoColorScheme` — site-wide visual impact
- All migration-related operations
- API keys, credentials, secret fields

Implementation: assign permissions to a `Staff Manager` Django group. Add Tier 1 users to the group. Do not assign permissions individually per user.

### Phase 3 — Staff portal expansion (future, planned)

Do not build Phase 3 features until the process and flow have been designed here first. The portal must be mobile-first (50%+ mobile usage expected). Navigation must be role-aware — hide sections the user's tier cannot access rather than showing disabled links.

**Candidate features for Phase 3 (not yet specced — do not build):**
- Weekly specials editor (side-by-side item library + current specials)
- Full menu management in portal (item editing, adding items and placing items — see *Menu item editing in the staff portal*; menus and categories — see *Menu builder in the staff portal*)
- ContentBlock / page content editor
- Member photo moderation queue
- Booking/event inquiry management (links to `apps.bookings`)
- Role management UI for Tier 1 to manage Tier 2 staff accounts

### What Claude Code must never do to the staff portal without explicit instruction

- Remove the superuser-only Django admin link from the Tools section
- Add Django admin links for non-superusers
- Build Phase 3 features not yet specced
- Grant menu editing access to the staff portal before Phase 3 is planned (the CSV import and the
  item editing spec'd in *Menu item editing in the staff portal* are the approved exceptions)
- Change the nav groupings (Operations / Content / Tools) without discussion
- Add inline color styles to portal templates — the same design system enforcement rules apply

## Menu item editing in the staff portal — E1–E3 BUILT (spec 2026-11-01)

Managers edit menu items — details, sizes, add-ons and pictures — from the portal, without Django
admin. Build in the phases at the end, one branch each. This is an approved exception to *Staff
portal phasing* ("no menu editing in the portal before Phase 3"), decided by James 2026-11-01.

### Why

- Item edits (a price, a description, sold out) currently need Django admin, which managers don't use.
- Pictures are painful: `/staff/menu/items/<pk>/images/` is a formset with **one** blank row
  (`extra=1`), a plain dropdown of media names (no thumbnails), and Save returns to the item list —
  so each extra picture means going back into the item.

### Decision log (James, 2026-11-01)

- **Scope now:** edit existing items' details + sizes (variations) + add-ons + pictures.
- **Adding items** — requested by James 2026-11-03, built (see *Adding an item*).
- **Placing items in categories** — approved by James 2026-11-03, built (see *Placements section*).
- **Not now, keep the design open for later:** deleting items (see *Future*).
- **One item page with sections:** Details · Sizes & add-ons · Pictures. Tabs on desktop, stacked on
  phone. Details and Sizes & add-ons share one **Save**. Pictures save on their own (no full-page
  submit), so adding photos never loses unsaved typing in the details form.
- **Picture picker: thumbnail grid, multi-select.** Searchable grid of the media library; tick
  several, "Add N pictures"; set main picture, reorder and remove on the same page; stay on the page.
  **Item page only** — no "assign to item" action on the media library page.
- **Long description: rich text** (CKEditor 5, same as Django admin) so formatting is kept.
- **Read-only (Tier 2) staff** get the same item page with no edit controls — useful for answering
  guest questions (allergens, sizes).
- **`has_variations` / `has_addons` are set automatically**: true when the item has at least one
  size / add-on, false when none. The checkboxes are not shown in the portal.
- **Slug never changes on rename.** Shown read-only on the page (it's the ID CSV files use).

### Access

| | Tier 2 (staff) | Tier 1 (manager) / superuser |
|---|---|---|
| Item list, item page (GET) | View | View + edit controls |
| Save details / sizes / add-ons | 403 | Yes |
| Picture add / remove / reorder / main | 403 | Yes |

Item page view: `staff_access = STAFF` (GET open to Tier 2, POST needs manager — the existing rule in
`permissions.has_access`). Picture endpoints and the picker: `staff_access = MANAGER`. Templates hide
edit controls with `staff_is_manager`.

### URLs and views (`apps/staff/`)

| URL | Name | View | Notes |
|-----|------|------|-------|
| `/staff/menu/items/<pk>/` | `staff:menu_item` | `MenuItemDetailView` | GET: page (read-only for Tier 2). POST: save Details + Sizes & add-ons |
| `/staff/menu/items/<pk>/pictures/` | `staff:menu_item_pictures` | `MenuItemPicturesView` | GET: the Pictures partial. POST `action=add|remove|primary|up|down` → returns the re-rendered partial |
| `/staff/menu/items/<pk>/pictures/picker/` | `staff:menu_item_picker` | `MenuItemPickerView` | GET `?q=&category=&page=` → grid fragment for the picker |
| `/staff/menu/items/<pk>/images/` | `staff:menu_item_images` | — | Kept as a **redirect** to `staff:menu_item` + `#pictures` so old links/bookmarks work. Remove the old formset view and `item_images.html` |

Item list (`/staff/menu/items/`): each row links to the item page (name is the link). The "Images"
button becomes **Edit** for managers / **View** for Tier 2. Keep the image-count column. After a save,
"Back to items" returns to the list **with the same filters** — thread `?next=` exactly like the media
library edit page (see *Media library page retention*).

### Details section

A `MenuItemForm(ModelForm)` in `apps/staff/forms.py`, grouped on the page:

- **Basics:** name, short_description, description (CKEditor5Widget, `config_name='default'`).
  Slug shown as read-only text.
- **Price:** price_display, price, sale_price.
- **Dietary & allergens:** is_vegetarian, is_vegan, is_gluten_free, is_dairy_free, is_nut_free,
  contains_shellfish, allergen_info, spice_level, calories.
- **Labels:** is_featured, is_chef_special, is_new, is_seasonal.
- **Availability:** is_available, available_from, available_until (time inputs).
- **Not in the form:** slug, has_variations, has_addons (automatic), preparation_time (unused on the
  site — confirm before adding), recurrence fields from `RecurrenceMixin` (`days_of_week` etc. — same
  decision as the CSVs), `available_game_day` (deprecated).
- Validation is the model/ModelForm's — do not re-implement rules in the view.
- Below the form, a **read-only "Appears on"** list from `MenuItemCategoryAssignment`: menu › category
  (› subcategory), with the special price if set, e.g. *Food Menu › Burgers — $14.50*. This is where
  placement editing will go later.

### Sizes & add-ons section

- Two inline formsets on the same form/Save: `MenuItemVariation` (name, size, quantity, price,
  description, order, is_default, is_available) and `MenuItemAddon` (name, price, description, order,
  is_default, is_available). `can_delete=True`, `extra=0`.
- **"Add a size" / "Add an add-on" buttons** add a blank row client-side from the formset's
  `empty_form` and bump `TOTAL_FORMS` (Alpine, plain global function per *Alpine.js* rule — no
  `alpine:init` listener). No page reload, no fixed number of blank rows.
- Details + both formsets validate together; save all in one `transaction.atomic()` only if all are
  valid; otherwise re-render with errors in place.
- After saving, set `has_variations` / `has_addons` from whether rows exist — put this in one model
  method, `MenuItem.sync_option_flags()`, and call it from here. Also call it after the CSV
  `variations` / `addons` imports so the two paths agree (and the CSV `has_variations` / `has_addons`
  columns then only matter for items with no rows — note this in the CSV section when built).
- On success: message "Saved", stay on the item page (redirect to it — POST/redirect/GET).
- **Unsaved-changes guard:** warn on leaving the page (`beforeunload`) when the details/sizes form
  has been changed and not saved.

### Pictures section

Rendered from a partial, `staff/menu/_item_pictures.html`, used both in the page and as the response
of every picture action. Actions use `fetch()` POST (CSRF token from the cookie/meta) and swap the
returned HTML into the section — the rest of the page is untouched. Without JS the section still
shows the current pictures.

- **Current pictures:** a row/grid of thumbnails in display order. Each shows the media name, a
  **Main** badge on the primary, and buttons: **Make main**, **↑ / ↓** (move; buttons, not drag —
  works on phones), **Remove**. Remove deletes the `MenuItemImage` link only, never the `MediaItem`
  or file; it asks to confirm with an inline "Remove? Yes / No", not a browser `confirm()` dialog.
- **Main picture rules:** `MenuItemImage.save()` already demotes the old primary — don't re-implement.
  The first picture added to an item with none becomes primary. Removing the primary makes the
  next picture (by order) primary. (Public templates already fall back to the first by order —
  `get_primary_media` — but storing it keeps the portal honest.)
- **Order:** new pictures go after the existing ones. ↑/↓ swap `display_order` with the neighbour;
  renumber 1..n on every change so there are no gaps or ties.
- **"Add pictures" opens the picker** (an Alpine modal, full-screen on phones):
  - Grid of `MediaItem.objects.filter(owner_type='staff', media_type='image')` — images only (videos
    can't be an item's picture), any `is_published` state, `select_related('category')`.
  - Search by name, filter by media category (default: the category whose name matches the item's
    first placement's category, if any — otherwise All). 48 per page with **Load more** (fetches the
    next page from `staff:menu_item_picker`).
  - Thumbnails use `loading="lazy"` (there are no generated thumbnails — full files are shown small).
  - Tap to select (tick overlay); pictures already on the item show **Added** and can't be selected.
    Footer: "N selected — **Add pictures**". One POST adds them all (`action=add`, `media_ids=…`),
    ignoring ids already attached (`unique_together` on menu_item + media_item) and rejecting
    non-staff / non-image ids.
  - After adding, the modal closes and the section shows the new pictures with a message
    "Added N pictures".
- Uploading new photos from the item page is **out of scope** (upload in the media library first).

### Help

`apps/staff/help.py`: add a page tip for `menu_item` (and update `menu_item_list`'s — "Images" is
now "Edit"); rewrite the menu-items help topic for the new page (find an item → edit details → sizes
and add-ons → pictures). Remove the `menu_item_images` tip with the old view. The existing tests
fail if a portal page has no tip.

### Tests (`apps/staff/tests/`)

- Tier 2: list and item page 200 with no edit controls; every POST (save, each picture action,
  picker) 403.
- Manager: save details; validation error re-renders with the typed values; add/edit/delete a size
  and an add-on in one save; `has_variations` / `has_addons` follow the rows; slug unchanged after
  rename; nothing saved when any part is invalid.
- Pictures: add several at once; duplicates ignored; video / member-owned ids rejected; first added
  becomes primary; make main; ↑/↓ renumbers; remove keeps the `MediaItem`; removing the primary
  promotes the next.
- Picker: search, category filter, paging; attached pictures marked Added.
- Old `/images/` URL redirects to the item page.
- `?next=` round trip returns to the filtered list.

### Phases

- **E1 — Item page + Details.** `MenuItemDetailView`, `MenuItemForm`, read-only Tier 2 view, "Appears
  on" list, list-page links + `?next=`, unsaved-changes guard, help. Old images page untouched.
- **E2 — Sizes & add-ons.** Inline formsets with add-row buttons; `MenuItem.sync_option_flags()`
  called from the portal and the CSV variations/addons imports.
- **E3 — Pictures.** Partial + actions + picker; redirect the old `/images/` URL and delete the old
  formset view/template; update help.

### E1 implementation notes (2026-11-01)

- `MenuItemDetailView` (`staff_access = STAFF`) + `MenuItemForm` (`apps/staff/forms.py`; field groups in
  `MENU_ITEM_GROUPS`, `read_only=True` disables every field for Tier 2). Template `staff/menu/item.html`.
- Tabs: `itemPage()` Alpine function; `#details` / `#pictures` hashes select the tab (E3's `/images/`
  redirect to `#pictures` lands on it). Below 769px the tabs are hidden and sections stack.
- Tier 2 sees the long description as rendered HTML (no CKEditor); CKEditor assets load only for managers.
- Unsaved-changes guard compares a `FormData` snapshot taken on load (CKEditor writes its textarea only
  on a real edit); after a failed save it always warns.
- "Appears on": `_appears_on(item)` in `apps/staff/views.py` — one line per menu showing each placement's
  category, "Not on any menu" when the category is on none; "Hidden here" when the placement is inactive.
- Pictures tab in E1 is view-only plus a "Change pictures" link to the old images page (managers).
- After save: redirect to the item page, carrying `?next=` only when it isn't the plain list URL.
- Tests: `apps/staff/tests/test_menu_item_edit.py`; `menu_item` added to Tier-2-readable pages in
  `test_permissions.py`.

### E2 implementation notes (2026-11-01)

- `VariationFormSet` / `AddonFormSet` (`apps/staff/forms.py`, prefixes `variations` / `addons`) sit in the
  same `<form>` as Details; the Save bar is under both tabs (hidden on the Pictures tab, desktop).
- Partials `staff/menu/_options.html` (one list + management form + `<template id="<prefix>-empty">`)
  and `_option_row.html`. `itemPage().addRow(prefix)` copies the template with the next index and bumps
  `TOTAL_FORMS`; unsaved new rows have a Remove button that deletes the DOM row (the missing index is
  an empty extra form, which Django skips); saved rows use the DELETE tick box.
- Tab ids: `details`, `sizes`, `pictures`. A failed save with valid Details opens on `sizes`
  (`initial_tab` in the context); the URL hash wins over it.
- `MenuItem.sync_option_flags()` runs after the portal save and after every CSV `variations` / `addons`
  row (`Kind.after_save`). Tier 2 sees sizes and add-ons as plain tables.
- The add/remove buttons are untested in a real browser here (headless Chromium lacks system libs on the
  dev machine); the server side is covered by `SizesAndAddonsTests`.

### E3 implementation notes (2026-11-01)

- `MenuItemPicturesView` and `MenuItemPickerView` (both `MANAGER`); partials `staff/menu/_item_pictures.html`
  and `_picker_grid.html`. Picture actions are ordinary `<form method="post">`s: `itemPage().pictureAction`
  sends them with `fetch()` (`X-Requested-With: fetch`) and swaps the returned partial into
  `#pictures-wrap`; without that header the view redirects to `#pictures` with a flash message.
- `_tidy_pictures(item)` renumbers `display_order` 1..n and makes the first picture main if none is;
  it runs before and after every action. Removing the main picture promotes the one after it (or before,
  if it was last). `MenuItemImage.save()` still does the demoting.
- Add: ids are filtered to `owner_type='staff'`, `media_type='image'`, not already attached; kept in the
  order picked. Picker: images with a file, ordered by name, 48 per page (`PICKER_PAGE_SIZE`); the grid
  marks already-attached pictures `Added` (disabled). The default category (`picker_category`) is the
  media category whose name matches the item's first placement's category.
- Picture changes don't touch the Details form, so they never trip the unsaved-changes warning.
- Like E2, the browser-side code (picker, swaps) hasn't been run in a real browser here; the views are
  covered by `PicturesTests`.

### Adding an item (2026-11-03)

- `/staff/menu/items/add/` (`staff:menu_item_add`, `MenuItemAddView`, `MANAGER`), linked by **+ Add Item** on
  the list (managers only, with `?next=`). Template `staff/menu/item_add.html`: the Details fields only, via
  the partial `_item_details_fields.html` shared with the item page (their styles are `ip-*` classes in
  `static/src/input.css` since S6).
- The slug comes from the name (`_unique_item_slug`: `-2`, `-3` … if taken). Saving redirects to the item
  page for sizes and pictures.
- A new item has no placement, so saving opens it on the On menus tab to place it; the message says so.
- Tests: `MenuItemAddTests` in `apps/staff/tests/test_menu_item_edit.py`.

### Placements section (On menus tab) — BUILT (spec 2026-11-03, approved by James)

Lets managers put an item on a menu from its page, so a new item can go live without a spreadsheet.
Requested by James 2026-11-03. CSV `placements` and the Whole menu sheet stay as they are.

**What a placement is:** an item goes into a *category*, and every menu showing that category then shows
it. So the portal places items in categories, not on menus, and the page must always say which menus
that means. Creating or arranging categories and menus stays out of scope (CSV / Django admin).

**Page:** a new tab, **On menus**, between Sizes & add-ons and Pictures (stacked on phones). It replaces the
read-only "Appears on" card under Details. Saving **+ Add Item** opens the new item on this tab.

**Saved rows**, one per placement, each with:
- Category name and the menus it reaches, e.g. *Burgers — on Food Menu, Event Food*. A category on no menu
  shows a warning: "Customers won't see this: the category isn't on a menu."
- Editable: subcategory (only that category's; hidden if it has none), position, special price, note, shown.
- **Save** per row and **Remove** with an inline "Remove? Yes / No". Remove deletes the
  `MenuItemCategoryAssignment` only, never the item or the category.

**+ Add to a category:** a dropdown listing each active category with its menus (*Burgers — Food Menu*),
leaving out a category the item is already in when it has no subcategories. Then the same fields.

**Once per subcategory** (decided by James 2026-12-07): an item can be placed in several subcategories of one
category (I.C. Mango under Beer › On Tap and Beer › Bottles), each placement with its own position, special
price and note. The database constraint `menu_placement_item_category_subcategory_uniq` is unique on (item,
category, subcategory) with `NULLS NOT DISTINCT`, so "no subcategory" also counts once per category. The forms
show "Already in Beer › On Tap. Pick another subcategory." The menu builder's picker still adds an item with
no subcategory and treats an item already in the category as added. CSV `placements` matches on item +
category + subcategory (`-` = none; blank = the item's only placement in the category, an error if it has
several); the Whole menu sheet keys placements the same way, and a blank subcategory line joins the item's
one named subcategory in that category. Changing a row's subcategory adds a placement, never moves one.
Django admin refuses to delete a subcategory when that would leave an item in its category twice with no
subcategory (`placements_blocking_subcategory_delete`). A blank position means the end of the
category (highest current `order` + 1); other items' positions are never changed (much existing data has
ties at 0, which this neither fixes nor depends on).

**Saving:** each action saves straight away and swaps the section in place, like Pictures, so it never
loses unsaved Details typing. Validation is a `ModelForm` (`subcategory`, `order`, `override_price`, `note`,
`is_active`, plus `category` on add); the subcategory must belong to the category. Errors show on the row.

**Access and URLs:** `/staff/menu/items/<pk>/placements/` (`staff:menu_item_placements`, view
`MenuItemPlacementsView`, `staff_access = MANAGER`). GET: partial `staff/menu/_item_placements.html`. POST
`action=add|save|remove`; fetch gets the partial back, a plain post redirects to `#menus`. Tier 2 sees the
same list read-only and gets 403 on every POST.

**Help and tests:** update the menu-items topic, *How menus work* and the `menu_item` / `menu_item_add` tips
(no more "use a spreadsheet to place it"), and the Add Item success message. Tests: Tier 2 read-only and 403;
add (end position, blank and given); category already placed refused; subcategory from another category
refused; bad price keeps the typed values; edit; remove keeps item and category; menus-reached text;
no-menu warning; plain-post redirect; `MenuItem` flags and `available_game_day` untouched.

**Built as:** `PlacementForm` / `PlacementAddForm` (`apps/staff/forms.py`), `_placements_context()` and
`MenuItemPlacementsView`; partials `_item_placements.html`, `_placement_fields.html`. Tab id `menus`. Each row is
its own `<form>` with a prefix (`p<pk>`, `new`). Typed but unsaved changes also trip the leave-page warning.
Like E2/E3, the browser-side code hasn't been run in a real browser here; `PlacementTests` covers the views.

**Not in this section:** creating categories or menus, reordering a whole category, the menus' own category
order, bulk placement.

### Item time bands (2026-11-03)

- `available_from` / `available_until` and an item's `days_of_week` now apply on the public site. All public
  placement queries filter with `available_now_q('menu_item__', check_days=False)` (`apps/menu/models.py`): the
  Available switch and the time band hide an item; its days don't (see *Off-day banner*). With the default
  `check_days=True` it must agree with `MenuItem.is_available_now`. Don't filter on `menu_item__is_available` alone
  in new public code.
- Local (Eastern) time; `RecurrenceMixin.is_active_today` also moved from UTC to local. A start after the end
  runs overnight. The day check uses the calendar day, so a Friday-only 22:00–02:00 item counts as off-day from
  midnight. Days are editable only in Django admin (recurrence stays out of the portal and CSVs).
- Tests: `apps/menu/tests/test_availability.py`.

### Off-day banner (2026-12-04, James; updated 2026-12-07; plan `docs/plans/done/day-availability-banner.md`)

- Items **and menus** limited to certain days are no longer hidden on their off days. They show dimmed, with an
  availability marker. Outside a time band an item is still hidden.
- **Rule: availability markers on cards are overlays and never change a card's size** (James 2026-12-06).
- `RecurrenceMixin.is_available_today` / `available_days_display` ('Saturday', 'Saturday and Sunday',
  'Friday–Sunday', 'Tue, Thu, Sat') / `available_days_short` ('Sat', 'Sat & Sun', 'Mon–Fri'), so both `MenuItem`
  and `Menu` have them.
- One partial, `menu/partials/_availability_banner.html` (`item=` an item or a menu):
  - `variant="pill"`: a corner pill, "Not today · Mon–Fri", absolutely positioned over the card (the card is
    `relative`), with the full text for screen readers.
  - `variant="row"` (the default): a bar under the text, "Not available today — Available Saturday and Sunday".
  - The old `variant="card"` strip and `.avail-banner--card` are removed (2026-12-07): nothing used them.
- `.avail-off` on an entry's container dims every child except the marker. Styles `.avail-banner--row|pill` in
  `input.css`; `.avail-off` is unlayered at the end.
- Which template passes which variant (as built, 2026-12-07):

  | Template | What it shows | Variant |
  |---|---|---|
  | `homepage_promo_card` (homepage hero) | a menu, or its random item | `pill` |
  | `menu_item_card` | an item | `pill`, bottom right |
  | `promo_item_card` | an item | `pill`, bottom right |
  | `homepage_item_card` | an item | `pill`, bottom right |
  | `menu_subcat_group` | an item in a subcategory list | `row` |
  | `promo_subcat_card` | an item in a subcategory list | `row` |
  | `promo_card` (Promotions) | a menu | `row` |
  | `menu_detail` | a menu | `row` |
  | `promo_grid` (homepage section) | a menu | `row` |

- Hero cards (`homepage_promo_card`, mockup option C, James 2026-12-07): **every** hero card has the same top
  padding (`pt-9`), available or not, so the pill clears the centred title and never changes a card's size. The
  menu's off day wins over its random item's. The item modal doesn't show a marker.
- Item cards (`menu_item_card`, `promo_item_card`, `homepage_item_card`; James 2026-12-07): the pill is a direct
  child of the card (`relative`), with `extra_class="avail-banner--bottom"` putting it bottom right, level with
  "View Details →" and clear of the name and price. The rule is unlayered at the end of `input.css` so it beats the
  pill's `top-2`. On homepage grid cards (no "View Details" line) it can sit over the end of a long description.
- `promo_card` (Promotions) keeps the `row` bar, an exception to the overlay rule: it's a menu card, not an item
  card (James 2026-12-07).
- Homepage slots, Promotions and a menu's own page check `is_currently_active` (active + dates) only; a menu's
  page still 404s outside its dates. `Menu.is_showing_now` (adds days) is now the staff dashboard's Active pill.

### Future (not specced — do not build without a spec update)

- Delete / archive an item.
- Upload photos from the item page.

### What Claude Code must not do here

- Delete `MediaItem` records or files from the item page.
- Show edit controls or accept edit POSTs from Tier 2 staff.
- Touch `available_game_day`, recurrence fields, or the menu-mode logic.
- Add inline colour styles beyond the portal's existing brand-variable pattern.

## Menu builder in the staff portal — B1–B3 BUILT (spec 2026-11-03, approved by James)

Requested by James 2026-11-03: build menus in the portal; adding a category to a menu brings its list of
items. An approved exception to *Staff portal phasing*, like item editing. Build in the phases below, and
run the release checks and ask before each commit.

### How it fits the data

- A menu lists categories (`MenuCategoryAssignment`); items belong to categories
  (`MenuItemCategoryAssignment`). So adding a category already brings every item in it, and items added to
  that category later appear too. The builder shows that list; it doesn't copy anything.
- **Items stay shared, never copied or picked per menu** (James, 2026-11-03).
- **Categories are shared.** 16 of the 22 categories are on 2+ menus. Changing a category's items changes every
  menu showing it, so the page must name those menus. Category *order* is per menu and affects only this one.

### Pages (`apps/staff/`, nav link **Menus** in Operations, above Menu Items)

| URL | Name | Notes |
|-----|------|-------|
| `/staff/menu/menus/` | `staff:menus` | List: title, type, role, active, homepage slot, category count. **+ Add Menu** for managers |
| `/staff/menu/menus/add/` | `staff:menu_add` | Settings form; saving opens the menu page |
| `/staff/menu/menus/<pk>/` | `staff:menu_detail` | Settings and Categories tabs (stacked on phones) |
| `/staff/menu/menus/<pk>/categories/` | `staff:menu_categories` | Partial + actions, fetch pattern as Pictures |
| `/staff/menu/categories/` | `staff:categories` | Every category (see *Category settings*); nav link **Categories** under Menus |
| `/staff/menu/categories/add/` | `staff:category_add` | New category (managers): the settings form |
| `/staff/menu/categories/<pk>/` | `staff:category` | A category's settings form and its option groups |
| `/staff/menu/categories/<pk>/option-groups/` | `staff:category_option_groups` | Option groups section: partial + actions |
| `/staff/menu/option-groups/<pk>/` | `staff:option_group` | An option group and its choices |

Access: list and page `STAFF` (read-only for Tier 2); every change and the add page `MANAGER`.

### Settings tab

- title, display_name, description, menu_type, is_active, active_from, active_until, days_of_week (tick boxes).
  Slug from the title, never changed (CSV ID).
- `valid_from` / `valid_until` only for weekly specials. `color_scheme` and `homepage_slot` only for promos
  (*Menu color rules*: only promos may use custom colors).
- `is_default` (legacy) not shown. The legacy `soho-menu` has `menu_type='combined'`, not in the choices: keep
  it valid while unchanged, don't offer it for new menus.
- **Live-site guard:** managers may set the role (James). Taking a role or homepage slot from another menu, or
  leaving a role empty, warns by name and needs a confirm tick (`confirm_live`) before saving; only one menu may
  hold a homepage slot (`MenuForm.save` empties the old holder's; CSV and admin aren't changed).
- **What settings really do**, stated in the form's help texts: `get_active_menus` ignores `is_active`, dates and
  days, so a role menu always shows. Homepage slots honour `is_active`, not dates. Promotions and a menu's own page
  honour `is_active` and dates (`is_currently_active`; a page outside its dates 404s). On off days all three still
  show, with a "Not available today" banner (*Off-day banner*, 2026-12-04). Weekly specials use their
  valid dates. Days were applied 2026-11-03, James; before that they did nothing.

### Categories tab

- Categories in display order, each collapsible with its **items listed**: name (links to the item page), price,
  special price, Shown; a count; and "Also on: Drinks Menu, Event Drinks".
- **Add a category:** dropdown of active categories not on this menu, grouped Food / Drinks, with item counts;
  it goes to the end of the list.
- ↑ / ↓ reorder categories on this menu only (renumbers `display_order` 1..n).
- **Remove from this menu** (inline Yes / No) deletes the `MenuCategoryAssignment` only. Category and items stay.
- **+ New category** (name, display name, food/drinks), then added to this menu. Display name defaults to the
  name, because blank hides the heading.
- **Items in a category:** **+ Add items** opens a searchable multi-select of the library (like the picture
  picker); items already there show Added. Item ↑ / ↓ renumber that category's positions 1..n, within a
  subcategory. **Take out of category** deletes the placement only. All say "Changes every menu showing this
  category" when it is on more than one.
- Item details stay on the item page; **+ Add Item** there is unchanged.

### Phases

- **B1** — Menus list, add, Settings tab, nav link, help. Tests: tiers, slug, type-specific fields, legacy
  `combined`, role and slot guards, promo-only colors.
- **B2** — Categories tab: list with items, add, new category, reorder, remove.
- **B3** — Items in a category: add via the picker, reorder, take out.

### B1 implementation notes (2026-11-03)

- `MenuForm` (`apps/staff/forms.py`, groups in `MENU_GROUPS`), `MenuListView`, `MenuAddView`, `MenuDetailView`,
  templates `staff/menu/menu_list.html`, `menu_form.html`. Slug via `_unique_slug`. Sections for other types are
  hidden by Alpine and also cleared in `clean()`. New menus must choose a type. A legacy type drops the
  `menu_type` field from the form.
- Tests: `apps/staff/tests/test_menu_builder.py`.

### B2 implementation notes (2026-11-03)

- `MenuCategoriesView` (`MANAGER`), `_menu_categories_context()`, `_tidy_menu_categories()`, forms
  `MenuCategoryAddForm` / `MenuCategoryNewForm`, partial `staff/menu/_menu_categories.html`, `menuPage()` Alpine
  function with tabs `#settings` / `#categories` (fetch pattern as Pictures; open sections stay open across a swap).
- A new category's name must be unique (case-insensitive), since CSV lookups by name refuse duplicates. Its blank
  display name becomes the name. Inactive categories aren't offered. New menus open on `#categories`.
- Browser-side code hasn't been run in a real browser here; `MenuCategoriesTests` covers the views.

### B3 implementation notes (2026-11-03)

- `MenuCategoriesView` gains `items_add`, `item_up`, `item_down`, `item_remove`; `MenuCategoryItemPickerView`
  (`staff:menu_category_items`, `?assignment=&q=&page=`, 48 per page) and `_item_picker_grid.html`. The picker lists the
  whole library, unavailable items included (flagged), and marks placed ones Added.
- `_tidy_category_items()` renumbers the whole category 1..n before a move, which also clears old ties at position 0
  (ties sort by name, so a first move can change the order of other tied items once). Moves stay within a subcategory.
- A category's rows and placements can only be acted on through a menu showing that category.
- Browser-side code hasn't been run in a real browser here; `CategoryItemsTests` covers the views.

### Category settings — Phase 5 of `docs/plans/PLAN-menu-option-groups.md` (approved by James 2026-11-18)

- **Pages:** `/staff/menu/categories/` (`staff:categories`) lists every category, inactive ones and ones on no
  menu included: name, heading, type, shown, the menus it's on, item count. Sidebar link **Categories** in
  Operations, under Menus (James chose the sidebar). `/staff/menu/categories/<pk>/` (`staff:category`) is the
  settings form; each row in a menu's Categories tab links to it (**Category settings**, `?next=` back to the menu).
- **Fields:** name (unique ignoring case, as in B2), heading customers see (`display_name`; blank hides the heading
  and subtitle), type, subtitle, description, background image (a dropdown of staff images), default order, shown
  (`is_active`), show disclaimer. Slug read-only.
- **Warnings:** the page names every menu showing the category. Switching **shown** off hides it on all of them, so
  it needs a confirm tick (`confirm_hide`), like the menu live-site guard.
- **"+ New category" in B2 is unchanged** (short form); staff use Category settings for the rest (James).
- **+ Add Category** (James, 2026-11-19) on the Categories page header, managers only: `/staff/menu/categories/add/`
  (`staff:category_add`, `CategoryAddView`, `MANAGER`) reuses `CategoryForm` and `category_form.html` (no slug,
  menus or option groups until saved). Slug from the name (`_unique_slug`); a blank heading defaults to the name,
  as in B2. Saving opens the category's page; the new category is on no menu until added from a menu's
  Categories tab.
- **Access:** `STAFF` views (read-only for Tier 2); saving needs `MANAGER`. Help tips for both pages.
- Phase 6 added an **Option groups** section to this page — see *Menu option groups*.
- **Built as** (2026-11-18): `CategoryForm` (`apps/staff/forms.py`, groups in `CATEGORY_GROUPS`; `read_only=True`
  disables every field for Tier 2; background images limited to staff images with a file), `CategoryListView` /
  `CategoryDetailView`, templates `staff/menu/category_list.html`, `category_form.html`. The menu page's
  Categories tab links each row to it (`menu_url` in `_menu_categories_context`). After a save it redirects to the
  page, keeping `?next=` unless it's the plain list. Tests: `apps/staff/tests/test_category_settings.py`.

### Not in scope

Deleting menus or categories (switch them off instead), copying a menu or category, arranging subcategories.

### What Claude Code must not do here

- Copy items into a menu: placement stays on the category.
- Delete an item, category or menu from these pages.
- Give non-promo menus custom colors, or touch `available_game_day`.

## Menu option groups — Phases 1–7 BUILT (plan: `docs/plans/PLAN-menu-option-groups.md`, rev 6)

Category-level choice lists from the printed menu (Signature Sauces & Dry Rubs, Dressings, Add to Any Salad)
and a category subtitle. Built one phase at a time; each phase updates this section.

### Rules (from the plan's decisions)

- **Option groups are not menu items.** They never appear in item grids, promo cards or homepage slots.
- **Item add-ons are `MenuItemAddon`** (D1): no free-text add-ons field. One line per item comes from
  `MenuItem.addons_display` ("Bacon +2 | Guacamole +2" — " | " since Phase 7.2, matching the printed menu;
  available add-ons only, reuses a prefetched `addons`).
  A cooked-to-order `*` on an item add-on goes in its name (D12).
- **Dietary ticks** (James 2026-12-07): dietary info is the ticks only — `is_vegetarian`, `is_vegan`,
  `is_gluten_free`, `is_dairy_free`, `is_nut_free`, `contains_shellfish`, listed once in `MenuItem.DIETARY_TAGS`
  with their card code and label (VE Vegetarian, VG Vegan Friendly, GF Gluten Friendly, DS Dairy Sensitive, NS Nut
  Sensitive, CS Contains Shellfish). Menu cards show the codes (`menu/partials/_dietary_codes.html`); the menu,
  event menu, promotions, menu detail and specials pages end with their legend (`_dietary_legend.html`); the pop-up
  shows the labels, with Contains Shellfish in its allergen section. The old one-value **Dietary type** dropdown
  (`dietary_type`) was copied onto the ticks on production (`copy_dietary_type_to_ticks --apply`, James 2026-12-07)
  and then removed with its column (migration `menu.0028`), its CSV column and the copy command.
- **Raw or undercooked items** (James 2026-12-07): `MenuItem.is_raw` ("Raw or undercooked (*)" on the staff item
  page). Menu cards show `*` after the name (`.raw-mark`), the pop-up title too, and the pop-up ends with the raw food
  disclaimer: the active block of content slot `menu_footer`, the same text categories show with `show_disclaimer`.
  Superusers edit that text as plain text on the staff Settings page (`apps/content/services.py`: `slot_text` /
  `set_slot_text`, one `<p>` per line). CSV: `is_raw` (items), `raw` (whole menu).
- **Add-on descriptions, blank prices and the pop-up heading** (James 2026-12-07): `MenuItemAddon.price` may be blank
  (no price shown); the item pop-up shows each add-on's description under its name (`item_to_json` sends it); the
  card line stays names and prices only. `MenuItem.addons_heading` names the pop-up's add-on list ("This week's
  soups"); blank shows "Add-ons". Staff set it in the Add-ons card; it is an `items` CSV column. Used for a weekly
  soup list: add-ons named by day, the soup as the description, no price, every day shown (James chose add-ons over a
  new model; the day is a title, not a rule about when it shows).
- **One price formatter** (D6): `menu_filters.currency`. `format_upcharge()` (`apps/menu/models.py`) gives
  "+7" / "+7.5" and `""` for None or 0, so a bare "+" never shows; used by `OptionChoice.display_upcharge` and
  `MenuItemAddon.display_upcharge`. `_currency` in `menu_tags.py` now calls the filter.
- **Subtitle vs description** (D2, D14): `MenuCategory.subtitle` is the small-caps tagline by the heading;
  `description` is the body paragraph. A blank `display_name` hides the heading and the subtitle only; the
  description still shows (19 of 22 categories have a blank `display_name` today).
- **Imports never delete** (D4): groups, choices and category links all have `is_active`.
- Groups may have no choices (D11); a category with only groups must still render (D15, Phase 4).

### Models (`apps/menu/models.py`, migration `menu/0022`)

- `OptionGroup`: `name`, `slug` (unique, filled from the name when blank with `-2`… on collision, never changed
  on rename: the CSV match key), `note`, `is_add_on` (show upcharges), `is_active`, `categories` (M2M through
  `CategoryOptionGroup`; reverse `MenuCategory.option_groups`).
- `OptionChoice`: `group` (`choices`), `name` (unique per group), `upcharge` (nullable, ≥ 0 on the model),
  `cooked_to_order` (renders `*`; needs the category's `show_disclaimer` for the footnote), `order`, `is_active`.
- `CategoryOptionGroup`: `category` (`option_group_links`), `group` (`category_links`), `order`, `is_active`;
  unique per category + group.
- Tests: `apps/menu/tests/test_option_groups.py`.

### Admin (Phase 2, `apps/menu/admin.py`)

- `OptionGroupAdmin`: choices inline (`OptionChoiceInline`) and a "Shown in categories" inline; list shows
  add-on flag, active, choice count and categories; slug prepopulated; searchable (used by autocomplete).
- `MenuCategoryAdmin`: `subtitle` before `description`; `CategoryOptionGroupInline` (autocomplete group,
  order, active) above the items inline.

### CSV (Phase 3, `apps/menu/importers.py`)

- `categories` kind gains an optional `subtitle` column (not on the whole-menu sheet, D13).
- Three kinds **appended after `placements`** so existing export file numbers stay put (`9-option_groups.csv`,
  `10-option_choices.csv`, `11-category_option_groups.csv`); they only depend on categories:
  - `option_groups`: name, slug, note, is_add_on, is_active — match on slug (else slugified name).
  - `option_choices`: group (slug or name, resolver `option_group`), name, upcharge, cooked_to_order, order,
    is_active — match on group + name.
  - `category_option_groups`: category, group, order, is_active — match on category + group.
- Never deletes: rows missing from a file are kept; switch off with `is_active = no`. Not on the whole-menu sheet.
- Portal import page and staff help list them automatically (`KIND_DESCRIPTIONS` / `KIND_EXAMPLES`); the help
  topic has a paragraph on the three files.

### Category settings (Phase 5)

Staff portal pages `staff:categories` / `staff:category` (subtitle and every other category field) — see
*Category settings* in the menu builder section.

### Staff portal option groups (Phase 6)

- **Category page section** (`#option-groups`, partial `staff/menu/_category_option_groups.html`,
  `CategoryOptionGroupsView`, `MANAGER`): POST `action=attach|new|up|down|detach`; fetch gets the partial back
  (`categoryPage().groupAction`), a plain post redirects to `#option-groups`. Lists attached groups with their
  choices and "Also used in"; **Add an existing group** (every group not attached, switched-off ones labelled);
  **+ Create group** (name, choices cost extra) creates and attaches it. Tier 2 sees the list read-only.
- **Detach switches the link off** (`is_active=False`), unlike B2's "Remove from this menu" which deletes: CSV
  imports never delete, so links stay consistent. Attaching the same group again **reactivates the old row**
  (never a second one). `_tidy_group_links()` numbers attached links 1..n; new and re-attached groups go last.
- **Group editor** `OptionGroupDetailView` (`STAFF`; POST needs `MANAGER`), template
  `staff/menu/option_group_form.html`: `OptionGroupForm` (name, note, choices cost extra, shown; slug read-only)
  plus `OptionChoiceFormSet` (name, upcharge, position, cooked to order, shown; DELETE on saved rows), reusing the
  item page's `_options.html` / `_option_row.html` and an `addRow` in `groupPage()`. Saved together in one
  transaction; a group with no choices is allowed (D11). Group names are unique ignoring case (CSV looks them up
  by name). Shared groups show "Also used in: …". `?next=` back to the category.
- Help: `option_group` tip, `category` tip, and an *Option groups* subsection in *How menus work*.
- Tests: `apps/staff/tests/test_option_group_editing.py` (includes the plan's done-when end to end). Like the
  other portal sections, the browser-side code (swap, add-row) hasn't been run in a real browser here.

### Public menu (Phase 4)

- Main menu pages only (`menu_sections.html` → `menu_category_section.html`). Promo / single-menu pages
  (`menu_detail.html`) are unchanged and show no option groups (default agreed in the plan; ask James to change).
- `{% get_category_option_groups category as option_groups %}` (`menu_tags.py`) runs **once per category in
  `menu_sections.html`** and is passed into the section; active groups with active links, in link order, choices
  prefetched as `active_choices`. A category renders when it has items **or** groups (D15).
- `menu/partials/_option_group.html` (**Phase 7.1**): each group is an entry **inside the section grid, a full
  row** (`md:col-span-3`) after the items and subcategory groups, styled like an item card but not one: a plain
  `<div>`, no photo, badges, "View Details", pop-up, hover or pointer. Group name in `.card__title`; the **note
  sits where an item's price goes** (`.menu-item__price`); choices underneath in `.menu-option-group__choices`,
  which looks like `.menu-item__desc` but is **never clamped** (don't use `.t-description` here). `*` for
  cooked-to-order. **Separators follow `is_add_on`** ("Choices cost extra"): on → " | " with upcharges, off → ", "
  (James, 2026-11-18). The portal's own choice summary keeps " · " (James).
- **The note is the price or a short note shown on the right** ("7", "Prices vary"), not a line under the name
  (help texts on the model, portal form and staff help say so; migration `menu/0023` is help text only).
- Subtitle renders under the heading (`.menu-category-subtitle`) and is hidden with it (D14).
- Item cards show `MenuItem.addons_display` (`.menu-item__addons`). The modal's add-on `price` is now
  `display_upcharge` ("+2"), so the modal no longer adds its own "+".
- CSS in `static/src/input.css` (`.menu-option-group*`, `.menu-category-subtitle`, `.menu-item__addons`), theme
  variables only. Subcategory list rows (`menu_subcat_group.html`) don't show add-ons.

## Menu CSV import / export (`apps/menu/importers.py`) — M1–M3 BUILT

Spec written 2026-10-21. Modelled on the CSV import in James's ShareBucketList site
(`apps/admin_tools/importers.py` there: one description of each kind, rows validated by the
normal ModelForms, preview → confirm, export in the same columns). Build in the phases at the end
of this section, one branch each. **Ask James** items must be answered before the phase that needs
them.

### Purpose

Load and update the menu from spreadsheets instead of the admin: new items, price changes, a new
promo menu, a whole seasonal change. Export the current menu, edit it in Excel/Sheets, re-import.

### Decision log

- **Upload → preview → confirm.** Nothing is saved until the user confirms the preview. The upload
  waits in the session between the two steps.
- **One file per kind**, imported in dependency order; each kind looks up the ones before it by
  slug or name. Export writes the same columns, so an export can be edited and re-imported.
- **Validation goes through ModelForms** (one small form per kind in `apps/menu/importers.py`, or the
  existing admin/staff forms where they exist), so imports obey the same rules as manual edits —
  including `Menu.role` rules and the `unique_together` constraints.
- **Blank cells keep existing values** on an update. To clear a field, use the literal `-`.
- **Imports never delete.** Rows missing from a file are left alone. (Deactivate with
  `is_active = no`.)
- **One transaction per import.** Any row error → the whole file is refused at preview; confirm
  re-validates and saves all rows or none.
- **Choice columns accept the code or the label** (`default_food` or `Default Food Menu`);
  booleans accept `yes/no`, `true/false`, `1/0`, `y/n` (blank = keep). Prices are plain numbers
  (`12.50`, no currency sign). Times `HH:MM` (24 h).
- **Dates in these CSVs are `m/d/yyyy`** (rule added 2026-10-23, same as ShareBucketList: `9/18/2027`,
  no leading zeros — what Excel shows and opens as a date in a US locale). Export and the template
  example rows write dates that way and date-times as `m/d/yyyy HH:MM` (Eastern); errors say "use
  M/D/YYYY" / "use M/D/YYYY HH:MM". Import accepts `m/d/yyyy` (with or without leading zeros) and still
  accepts `yyyy-mm-dd` (and `yyyy-mm-dd HH:MM`), so older exports re-import. **Never accept
  `d/m/yyyy`.** Export folder names (`menu-export-YYYY-MM-DD/`) stay ISO so they sort.
  Implemented 2026-10-23 in `apps/menu/importers.py` (`format_date` / `format_datetime` /
  `parse_date` / `parse_datetime`; forms still receive ISO internally), with tests in
  `DateFormatTests`; the upload page and staff help show `9/18/2027`.
- **Images are not in the CSV.** They stay in the media library and the existing
  item page's Pictures tab (`/staff/menu/items/<pk>/#pictures`).
- **`MenuItem.description` (CKEditor) is imported as plain text** wrapped in `<p>` per paragraph;
  export writes it back as plain text (tags stripped). `short_description` is the main text column.
- **Access: Staff Manager tier (Tier 1) and superusers** — decided by James 2026-10-21, an explicit
  exception to *Staff portal phasing*'s "no menu editing in the portal before Phase 3". Read-only
  (Tier 2) staff never see the pages or link.
- `available_game_day` (deprecated) is never read or written.

### Kinds, order and columns

Match key = how a row finds an existing record (match → update, no match → create).

| # | Kind | Match key | Columns |
|---|------|-----------|---------|
| 1 | `categories` (`MenuCategory`) | `slug` (else slugified `name`) | name, display_name, slug, category_type, description, order, is_active, show_disclaimer |
| 2 | `subcategories` (`MenuSubCategory`) | `category` + `name` | category (slug or name), name, display_name, slug, description, order, is_active |
| 3 | `items` (`MenuItem`) | `slug` (else slugified `name`) | name, slug, short_description, description, price_display, price, sale_price, is_vegetarian, is_gluten_free, is_vegan, is_dairy_free, is_nut_free, contains_shellfish, allergen_info, spice_level, calories, preparation_time, is_featured, is_chef_special, is_new, is_seasonal, is_available, available_from, available_until, has_variations, has_addons |
| 4 | `variations` (`MenuItemVariation`) | `item` + `name` | item (slug or name), name, description, price, size, quantity, order, is_default, is_available |
| 5 | `addons` (`MenuItemAddon`) | `item` + `name` | item, name, description, price, order, is_default, is_available |
| 6 | `menus` (`Menu`) | `slug` (else slugified `title`) | title, display_name, slug, description, menu_type, role, is_default, color_scheme (name), homepage_slot, valid_from, valid_until, is_active, active_from, active_until |
| 7 | `menu_categories` (`MenuCategoryAssignment`) | `menu` + `category` | menu (slug), category (slug or name), display_order |
| 8 | `placements` (`MenuItemCategoryAssignment`) | `item` + `category` | item, category, subcategory, order, override_price, note, is_active |

- Recurrence fields from `RecurrenceMixin` (`days_of_week`, etc.) are **not** in any CSV — James,
  2026-10-21: a minor setting, edited per menu instead: the portal's menu Settings form (B1) edits a menu's days.
  An item's days are still edited only in Django admin.
- An unknown column is an error (catches typos); missing optional columns are fine.
- A lookup that matches nothing (e.g. a placement naming a category that doesn't exist) is a row
  error with the value shown — never a silent create.
- **Ask James:** also offer a single **"whole menu" sheet** for staff (one row per item placement:
  menu, category, subcategory, item, price, short description, flags) that creates/updates kinds 1, 3,
  6, 7 and 8 in one go? Recommended as Phase M3, after the per-kind import works.

### Where it lives

- `apps/menu/importers.py` — `KINDS`: for each kind its model, match key, columns, lookups and
  export order; `parse(kind, csv_text)` → rows with `new` / `update` / `unchanged` / `error`, the
  field changes (old → new) and notes; `apply(kind, csv_text)` re-parses and saves all rows in one
  transaction or raises `ImportRefused`. Takes the raw text (not parsed rows) so confirm always
  re-validates — M2 keeps the uploaded text in the session. `export_csv(kind)` writes the same
  columns (UTF-8 with BOM for Excel); `read_csv_bytes()` accepts UTF-8 (± BOM) or Windows-1252.
  Pure enough to test without views (`apps/menu/tests/test_importers.py`).
- Views in `apps/staff/` (`StaffRequiredMixin`, `staff_access = MANAGER`):
  `/staff/import/` (choose kind, upload), `/staff/import/preview/` (table of rows: New / Update /
  Error, changed fields highlighted, Confirm disabled while any row has an error),
  `/staff/import/template/<kind>.csv` (header row + one example row) and
  `/staff/export/<kind>.csv` (current data, same columns). Linked from the portal's **Tools**
  section, rendered for the Staff Manager tier and superusers (`staff_is_manager`).
- Management commands: `python manage.py export_menu [dir]` (all kinds, one CSV each) and
  `python manage.py import_menu <kind> <file> [--apply]` (dry run by default, prints the preview).
- The portal help (`apps/staff/help.py`): add a topic and a "How this page works" tip for the new
  pages — the existing tests fail if a portal page has no tip.
- Portal templates follow the existing rules: brand CSS custom properties, no inline colours,
  mobile-first.

### M1 implementation decisions (2026-10-21)

- **Validation per row uses a ModelForm of exactly the fields that row sets** (all columns on a
  create). That is how blank-keeps works, and it means a stored value that no longer passes today's
  rules (e.g. the legacy `soho-menu` with `menu_type='combined'`) still round-trips while unchanged.
- **Ambiguous names are errors**: an `item`/`category` lookup by name that matches more than one
  record asks for the slug (two items are named "Crispy Arancini").
- **Menu roles**: the same non-`none` role on two rows of one file is an error; taking a role from a
  menu not in the file is allowed and shown as a note (`Menu.save()` then demotes the old holder).
- **New subcategory slugs** default to `<category-slug>-<name>` (existing convention, e.g. `wine-red`).
- **Menu `active_from` / `active_until`** are date-times: `m/d/yyyy HH:MM` Eastern (ISO
  `YYYY-MM-DD HH:MM` still accepted; see the date rule above); a bare date means midnight.
- **Description**: if the imported plain text equals the stored HTML with tags stripped, the HTML is
  kept, so a round trip never loses formatting.
- `export_menu` writes `1-categories.csv` … `8-placements.csv` (default folder
  `menu-export-YYYY-MM-DD/`); `import_menu` exits non-zero on errors.

### M2 implementation notes (2026-10-21)

- Views `MenuImportView`, `MenuImportPreviewView`, `MenuImportTemplateView`, `MenuExportView` in
  `apps/staff/views.py`, all `staff_access = MANAGER` (superuser-only in the first M2 build). URL names `staff:menu_import`,
  `staff:menu_import_preview`, `staff:menu_import_template` / `staff:menu_export` (`<slug:kind>.csv`).
- The upload (decoded text, kind, filename) waits in `request.session['menu_import']` until
  Confirm or Cancel; uploads over 2 MB are refused. The preview lists only new / changed / error rows
  (unchanged rows are counted). Confirm runs `apply()`, so it re-validates; on refusal the session is
  kept and the errors shown.
- `KIND_DESCRIPTIONS` and `KIND_EXAMPLES` in `importers.py` feed the upload page and the templates.
- Tools nav link "Import / Export" (was "Menu Import / Export" until events were added) shows for managers and superusers (above the superuser-only
  Settings and Django Admin links).

### M3 implementation notes — "whole menu" sheet (2026-10-21, James approved)

- `apps/menu/whole_menu.py`. One row per item placement on a menu. Columns: `menu`, `menu_type`,
  `category`, `category_type`, `category_order`, `subcategory`, `item`, `price`, `special_price`,
  `item_order`, `short_description`, `note`, `available`, `featured`, `new`, `chef_special`,
  `seasonal`, `vegan`, `gluten_free`, `dairy_free`, `nut_free`, `shown` (mapping in `COLUMN_MAP`).
- Each row is split into rows for kinds categories → items → menus → menu_categories →
  placements, merged per record and run through the engine in that order inside one transaction
  (each stage saved so the next can find it). `parse_sheet()` runs everything then rolls back — an
  exact preview; `apply_sheet()` keeps it or raises `SheetRefused`. Stops at the first stage with
  errors (`stopped_at`); errors carry the sheet's line numbers (`Row.sheet_lines`).
- Unknown `menu` / `category` / `item` names **create** records; a new menu needs `menu_type`
  (the model default would make it a promo). Subcategories must already exist.
- `price` = the item's own price; `special_price` = `override_price` for that placement.
- Repeated values must agree across rows (canonical compare, so `12` = `12.00`); blank never conflicts.
- Order is explicit: `category_order` / `item_order`; blank keeps, and new links go after the
  existing ones in sheet order — so an unchanged export re-imports with no changes.
- Export (`whole_menu.export_csv()`): every placement in every category on every menu, in display
  order; items in categories on no menu are not included. Portal kind `whole_menu` (first option on
  `/staff/import/`), `export_menu` writes `0-whole-menu.csv`, `import_menu whole_menu <file>`.
- Recurrence fields stay out of all sheets (James decided, see *Kinds, order and columns*).

### Phases

- **M1 — Import/export engine + commands.** `importers.py`, kinds 1–8, `export_menu`,
  `import_menu --apply`. Tests: each kind create/update/blank-keeps/`-`-clears; choice code and
  label; booleans; unknown column; unmatched lookup; whole file refused on one bad row; round trip
  (export → import → no changes); `role` rules enforced through the form.
- **M2 — Staff portal pages.** Upload, preview, confirm, templates, export; Staff Manager tier; help
  topic and tips. Tests: non-superuser staff get 403 and see no Tools link; preview saves nothing;
  confirm saves; session cleared after confirm; CSV templates download with the right headers.
- **M3 — "Whole menu" sheet.** Built — see M3 implementation notes.

### Events CSV import (2026-10-25)

- `apps/events/importers.py` defines one more `Kind` (`events`, `EventDay`) run by the same engine
  (`importers.parse/apply/export_csv/template_csv` accept a `Kind` as well as a menu kind name), so
  all cell rules above apply. Columns: `id`, date, event_type, label, team, home_away, game_time,
  limited_menu, limited_menu_lead_hours, is_active.
- Match: `id` (a `key` column — exported, used only to find the record, never saved) if given, else
  the same date + event_type + team + label (case-insensitive). An unknown id is an error; two existing
  events matching the natural key ask for the id. Changing an event's date needs its id.
- New games: `EventDay.save()`'s home/away `limited_menu` default applies when the cell is blank (shown
  as a preview note); an explicit `limited_menu` wins (re-set after save via the kind's `after_save`).
- Portal: kind `events` on `/staff/import/` (open preselected with `?kind=events`; Events page has an
  "Import / Export CSV" button for managers). Confirm redirects to the Events page. Same `MANAGER`
  access as adding/editing events. No management command.
- `has_variations` / `has_addons` on the items CSV: since E2 (2026-11-01) importing a size / add-on
  sets them from the rows, so the columns only matter for items with no sizes / add-ons.
- Time cells accept 12-hour times too (`6:40 PM`, `4pm`) — Excel saves time cells as displayed. This
  applies to every kind.
- Tests: `apps/events/tests/test_importers.py`.

### What Claude Code must not do here

- Delete records from an import.
- Show the import/export pages or links to read-only (Tier 2) staff.
- Touch `available_game_day`, images, or the menu-mode logic.
