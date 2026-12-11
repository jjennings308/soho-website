# Plan: Site popups and newsletter sign-up sources

**Project:** SoHo Pittsburgh website (`jjennings308/soho-website`)
**Status:** in progress (phase 6)

**Goal:** Staff can run several popups (for example a December gift card promo and an always-on newsletter ask). Any popup can carry a "Join our list" button. A standalone `/subscribe/` page serves table QR codes. Subscribers stop seeing subscribe asks without losing promo popups, and every sign-up records where it came from.

If this plan and the code or the docs disagree, **stop and flag it**. Phase 0 is a review only: nothing changes until James approves.

---

## What the code does today (read before starting)

- `apps/core/models.py` `SitePopup`: `activate()` switches every other popup off, so only one can be live. `get_active()` returns that one.
- `apps/core/templates/core/components/site_popup.html` is included **only** by `core/home.html`, with the popup put into context by `HomeView` (`apps/core/views.py`, `context['site_popup']`).
- `show_subscribe_form` **replaces** the CTA button (if/elif). A popup can't have both.
- JS `sitePopup()` skips **every** popup when `localStorage.soho_subscribed` is set, including promo popups. Closing is stored in `sessionStorage`, so the popup returns on every new visit.
- `soho_subscribed` is set by `members/partials/subscribe_form.html` (on "Almost there" and "already subscribed") and by `members/confirm_success.html`.
- `/subscribe/` (`members:subscribe`) is **POST only**. A GET returns 405.
- `SoHoMember` has no sign-up source.
- The popup form (`apps/staff/forms.py` `PopupForm`) leaves out `image`, with a comment that a media picker is coming. The picture picker on the menu item page (`apps/staff/templates/staff/menu/item.html`, "Picture picker" modal; views near `PICKER_PAGE_SIZE` in `apps/staff/views.py`) is the one to reuse.
- `apps/staff/help.py` tips say "Only one popup can be live at a time"; that changes.
- `core/legal/privacy.html` says dismissals are kept in session cookies; that changes.
- The newsletter-interests plan (`docs/plans/done/newsletter-interests.md`) put interest tick boxes on the confirmation page. They stay there. D14 also offers them on `/subscribe/`.

---

## Decisions (James, 2026-12-11)

| # | Question | Decision |
|---|---|---|
| D1 | Several live popups | Several popups can be active. Each has `priority` (higher wins) and optional `starts_at` / `ends_at`. **At most one popup per page view**: the highest-priority one this visitor qualifies for. Remove the "switch the others off" behaviour from `activate()`. |
| D2 | What a popup shows | New `subscribe_mode`: `none` / `button` (links to `/subscribe/?src=<popup's source slug>`) / `form` (inline form, today's behaviour). The main CTA (`cta_label` + `cta_url`) works independently, so a popup can have a CTA **and** a subscribe button or form. Replaces `show_subscribe_form`. |
| D3 | Hide from subscribers | New `hide_from_subscribers` checkbox. Defaults on when `subscribe_mode` is `form`, otherwise off (the form sets the initial value; the model default is False). When off and the visitor has `soho_subscribed`, the popup still shows but its subscribe button or form is hidden. A popup with this on counts as a **subscribe popup** for D8. |
| D4 | Dismissal memory | New `dismiss_days` (default 14). Closing stores it in `localStorage` under `soho_popup_<id>` as JSON `{"until": <ms timestamp>, "closes": <n>}`. Editing a popup doesn't bring it back; staff make a new popup for that. |
| D5 | Where popups show | New `show_on`: `all_but_menu` (default) / `home` / `all`. **Never** on: the `menu` namespace (unless `all`), the `members` namespace (subscribe, confirm, preferences, unsubscribe), `core:privacy`, `core:terms`, `core:accessibility`, anything under `staff/` or `admin/`, and error pages. |
| D6 | Subscribe page | `GET /subscribe/` renders a standalone page that works on phones: heading, intro and the existing form partial, plus optional interest tick boxes (D14). Default wording is in the template; a `SignupSource` (D7) can override the heading and intro. No popups on this page. |
| D7 | Sign-up sources | New `members.SignupSource`: `slug` (unique, never changes), `label`, `is_active`, `page_heading` (blank), `page_intro` (blank). Staff Managers edit them in the **Newsletter** section of the portal (Staff can view). Seed `subscribe-page` (the default when `?src=` is missing or unknown) and `footer`. Each popup gets its own source automatically (D17). **No offer fields yet.** |
| D8 | Asking forever | A subscribe popup (D3) stops for good in that browser after **3** closes. Promo popups have no such limit. |
| D9 | When the popup appears | New `trigger`: `delay` (uses `show_delay` seconds, as today) or `scroll` (new `scroll_percent`, default 50). Whichever is chosen. No exit-intent trigger. |
| D10 | Display style | New `style`: `modal` (as today) or `slide_in` (corner card, no backdrop, doesn't block the page). **On screens under 768px wide, every popup is a bottom sheet** no taller than about 40% of the screen (Google penalises mobile popups that cover the page). |
| D11 | Accessibility | Modal: `role="dialog"`, `aria-modal="true"`, `aria-labelledby` on the heading, focus moves into the popup when it opens, stays inside while open, returns on close, Escape closes. The slide-in and bottom sheet use `role="dialog"` without `aria-modal` and **never take focus**. |
| D12 | Logged-in staff | No popups for authenticated `is_staff` users, except through the preview link (D20). |
| D13 | "Subscribed" flag | Keep setting `soho_subscribed` when the form returns "Almost there" or "already subscribed" (before confirmation). Unsubscribing doesn't clear it. |
| D14 | Interests on `/subscribe/` | Optional tick boxes for active interests on the subscribe page **only** (not in popups or the footer). Ticking none means everything, as now. The confirmation page still offers them. |
| D15 | Recording the source | New `SoHoMember.source` (FK to `SignupSource`, `null=True`, `on_delete=PROTECT`), set **only when the member is created** and never overwritten. The form partial carries a hidden `src` field. Shown in the staff subscriber list and the CSV export (`apps/members/export.py`). |
| D16 | Room for an incentive | Add one function in `apps/members/newsletter.py`, e.g. `on_member_confirmed(member)`, called by `ConfirmView` and holding what confirmation does now. A future incentive adds offer fields to `SignupSource` and one branch here. Nothing else to build now. |
| D17 | A source for each popup | **Amended 2026-12-11 (James):** the link lives on the source side, `SignupSource.popup` (`OneToOneField` to `core.SitePopup`, null, `SET_NULL`, `related_name='signup_source'`), because a foreign key from `core` up to `members` breaks the layer rules. `popup.signup_source` still works. A `members` signal creates the source on the popup's first save: slug `popup-<pk>`, label `Popup: <title>`. Deleting a popup keeps its source and sign-ups. Duplicating a popup creates a new source. ~~`SitePopup.signup_source` FK, `PROTECT`~~ (breaks the layer table). |
| D18 | Image | Add `image` to the popup form using the **shared media picker** (D24) in single-picture mode. |
| D19 | Body text | CKEditor with a new minimal `popup` config in `CKEDITOR_5_CONFIGS` (bold, italic, link). Change `SitePopup.body` to `CKEditor5Field(blank=True)`; existing plain text is still valid HTML, so no data migration beyond the field change. Rendered with `|safe`, the same rule as the other CKEditor fields. |
| D20 | Preview | (a) The portal form's preview is the **real popup template** rendered by the server (a small staff-only view returning the partial for the unsaved form data), refreshed as staff type (debounced). This replaces the JS copy. (b) A **"Preview on site"** link: `/?popup_preview=<id>`, honoured only for Staff Managers. It shows that popup at once, ignoring the schedule, cooldown, subscribed flag and D12. |
| D21 | Stats | Send Umami events when `window.umami` exists: `popup-shown`, `popup-closed`, `popup-cta`, `popup-subscribe-click`, each with `{id: <pk>}`. The portal popup list shows a **sign-up count** per popup (members whose `source` is the popup's source). No database counters. |
| D22 | Popup list | Status labels: **Live** (active and within dates), **Scheduled** (active, starts later), **Expired** (active, ended), **Off**. Sort by status, then priority. Add a **Duplicate** action (copies all fields, `is_active=False`, title gets " (copy)"). |
| D23 | QR codes | On each `SignupSource`, a **Download QR code** action (SVG and PNG) pointing to the absolute URL `/subscribe/?src=<slug>`. Use `segno` (add to `requirements/base.txt`). Staff Manager only. |
| D24 | Shared picker | Move the picture picker out of `staff/menu/item.html` into `staff/components/media_picker.html`, plus a `staff:media_picker` endpoint, with `single` / `multiple` modes. It stays inside the `staff` app (no new app). The menu item page switches to it **first**, with no visible change, before the popup form uses it. |
| D25 | Moving existing popups over | Data migration: `show_subscribe_form=True` → `subscribe_mode='form'`, `hide_from_subscribers=True`; otherwise `subscribe_mode='none'`. Every popup: `priority=0`, no dates, `dismiss_days=14`, `style='modal'`, `trigger='delay'`, `show_on='all_but_menu'`. `is_active` is unchanged. Create each popup's source (D17). Then remove `show_subscribe_form`. |
| D26 | Privacy page | Replace the cookie paragraph: popup choices are remembered in the browser's local storage; we record how you joined the mailing list; site analytics (Umami) use no cookies; no consent banner is needed. |
| D27 | Help text | Rewrite the `popups`, `popup_add` and `popup_edit` tips in `apps/staff/help.py` and the popups help section for the new rules. Add tips for the new sign-up source pages. |
| D28 | Permissions | Popups, sign-up sources and QR downloads: `MANAGER` (Staff can view where the portal already allows GET views). |
| D29 | Commits | Run the release checks, then **ask James before committing**. |

---

## How to work

- One phase at a time. At the end of each phase, summarise the diff, run the release checks and wait for James before committing or continuing.
- Read the existing code first and reuse it: `TimeStampedModel`, the staff mixins and `staff_access` levels, the existing popup views and templates, `apps/members/export.py`, the existing throttling in `SubscribeView`.
- Make surgical edits. Put validation on the model (`clean()`: `ends_at` after `starts_at`; `scroll_percent` 10–90; a `button`/`form` subscribe mode or a CTA, or the popup has nothing to click, which is a warning only).
- Each phase updates a **Site popups** section in `docs/architecture/README.md` with the D-rules it built, so the next session knows they exist. Lasting rules move to `AGENTS.project.md` when this plan moves to `docs/plans/done/`.

---

## Phase 0: Review and status report (no changes)

- Read everything listed in "What the code does today" and confirm it still holds.
- Check the menu item picker's endpoint and JS and report how D24's single/multiple split would work.
- Report any conflict with this plan, then wait for James.

**Done when:** James has read the report and said go.

## Phase 1: Shared media picker (D24)

- Move the modal markup, its Alpine state and the paging endpoint into `staff/components/media_picker.html` and a `staff:media_picker` view (search, category filter, 48 per page, "Load more" as now).
- Mode via an include parameter: `multiple` (returns a list of ids, as now) or `single` (picking one closes the modal and fills a hidden input plus a thumbnail).
- Switch `staff/menu/item.html` to the shared component.
- Tests: the endpoint pages and filters correctly; the item page still adds pictures (existing tests pass unchanged).

**Done when:** adding pictures to a menu item on dev works exactly as before.

## Phase 2: Models and migrations (built 2026-12-11; migrations 0005–0008 members, 0053–0058 core) (D1–D5, D7, D9, D10, D15–D17, D19, D25)

- `members.SignupSource` (D7) and a migration that seeds `subscribe-page` and `footer`.
- `SoHoMember.source` (D15).
- `SitePopup`: `priority`, `starts_at`, `ends_at`, `subscribe_mode`, `hide_from_subscribers`, `dismiss_days`, `show_on`, `trigger`, `scroll_percent`, `style`, `signup_source`; `body` becomes `CKEditor5Field` (D19).
- Data migration per D25, then a migration removing `show_subscribe_form`.
- `activate()` no longer touches other popups. Replace `get_active()` with a queryset method, e.g. `SitePopup.objects.live(now)` (active, within dates, ordered by `-priority`, `-created_at`).
- `on_member_confirmed(member)` in `newsletter.py` (D16); `ConfirmView` calls it.
- Tests: the live queryset (dates, priority order, inactive excluded); the data migration's mapping; a source is created on the first save and on duplicate; `on_member_confirmed` sets `confirmed_at`/`is_active` as before.

**Done when:** migrations run on a copy of the server data and the existing popup looks the same on the home page.

## Phase 3: Which popups a page offers (D5, D12, D20b) (built 2026-12-11 on `site-popups-candidates`)

- A context processor (or a template tag included from `base.html`) that builds the **candidate list** for this request: `live()` popups whose `show_on` allows this page, none on the excluded pages (D5) and none for staff (D12). Keep it small: at most 5 candidates. Visitor-specific filters (subscribed flag, cooldown, close count) are applied in the browser (Phase 4), because the server can't see `localStorage`.
- `?popup_preview=<id>` for Staff Managers returns just that popup, flagged as a preview.
- Include the popup component from `base.html` and remove the include from `core/home.html` and `site_popup` from `HomeView`.
- Tests: home, menu, subscribe, privacy and staff URLs get the right candidates for each `show_on`; staff get none; preview works for a manager and is ignored for anonymous users and Staff-tier users.

**Done when:** the candidate list is right for every page type on dev.

## Phase 4: The popup component (D2–D4, D8–D11, D13, D21) (built 2026-12-11 on `site-popups-component`)

- Render every candidate hidden; JS picks the **first** one that passes: not `hide_from_subscribers` while `soho_subscribed` is set; not inside its `until`; not a subscribe popup closed 3+ times. Show only that one, then stop.
- Triggers per D9. Styles per D10, including the bottom sheet under 768px (Tailwind breakpoint, tokens from `theme.css`; no new hard-coded colours beyond the popup's own colour fields).
- Subscribe button/form per D2/D3, with the hidden `src` = the popup's source slug. The CTA and subscribe parts render independently.
- Closing writes `soho_popup_<id>` per D4 and increments `closes`. Clicking the CTA counts as a close.
- Accessibility per D11. Umami events per D21.
- `subscribe_form.html`: add the hidden `src` field (the footer include passes `footer`).
- Tests (Django): markup for each `subscribe_mode`; `role`/`aria` attributes; the `src` field value. Then James checks on dev on a phone and on desktop.

**Done when:** on dev, a promo popup and a subscribe popup can both be live; subscribing hides the subscribe one but not the promo; closing keeps it away for the set days; phones get the bottom sheet.

## Phase 5: Subscribe page, sources and QR codes (D6, D7, D14, D15, D23)

- `SubscribeView.get` renders `members/subscribe.html` using the source from `?src=` (inactive or unknown → `subscribe-page`). Heading and intro come from the source if set, otherwise the template default. Optional interest tick boxes (D14).
- `SubscribeView.post` reads `src` and interests; sets `source` only on create (D15); saves ticked interests on create (and on retry while unconfirmed). Keep the existing throttles and honeypot.
- Portal, Newsletter section: sign-up source list (label, slug, active, sign-up count), add/edit form (label, slug on create only, heading, intro, active), and **Download QR code** (SVG/PNG, D23). Popup sources are listed but their slug can't be edited.
- Subscriber list and CSV export show the source.
- `noindex` is **not** needed: the subscribe page may be indexed. Add it to the sitemap only if James asks.
- Tests: GET with known/unknown/inactive `src`; POST sets the source once; a second sign-up from another source doesn't change it; QR download returns SVG and PNG for managers and 403 for Staff-tier; export includes the source column.

**Done when:** scanning a downloaded QR code on a phone opens the page with that source's heading, and signing up records the source.

## Phase 6: Staff portal popup editor (D17–D22, D27)

- `PopupForm`: all new fields, grouped (Content / Buttons / When and where / Look), with the image via the shared picker (single mode) and the `popup` CKEditor config.
- Live preview from the server (D20a) replaces the JS preview; keep the colour presets and pickers.
- "Preview on site" link (D20b) on the edit page.
- List: status labels, sort, sign-up count, Duplicate (D22). Activating no longer switches others off.
- Help tips and section (D27).
- Tests: form saves every field; preview view returns the partial and needs MANAGER; duplicate copies fields with a new source and `is_active=False`; list status for each date case.

**Done when:** James can build the gift card popup and the newsletter popup entirely from the portal and preview both.

## Phase 7: Privacy text and wrap-up (D26)

- Update `core/legal/privacy.html` per D26.
- Update `docs/architecture/README.md`; move lasting rules (D3, D5, D8, D12, D13, D15, D16) to `AGENTS.project.md`; move this plan to `docs/plans/done/`.

**Done when:** the release checks pass and James has checked the privacy wording.

---

## Next task

Phase 6 is built on `site-popups-editor`: the staff popup form has every field in four sections (Content, Buttons, When and where, Look), the picture through the shared picker in single mode, the `popup` CKEditor config for the body, and a preview that is the real component rendered by `staff:popup_preview` into an iframe (Desktop and Phone widths, refreshed as the form changes). The edit page and the list have **Preview on site**. The list shows Live / Scheduled / Expired / Off, sorts by status then priority, shows the sign-up count, and has **Duplicate**. The dashboard Popup card counts live popups. Help tips and the Site popups help section are rewritten.

Not verifiable without a browser: the preview refresh (it polls the form once a second, because the rich-text editor fires no ordinary input events), the picture picker inside the form, and the phone layout.

Then phase 7 (privacy text per D26 and wrap-up).

## Not in scope (later, if James asks)

- **Sign-up incentive.** Add offer fields to `SignupSource` and send the offer from `on_member_confirmed` (D16).
- Exit-intent trigger, top-of-page bar style, per-page targeting beyond `show_on`, database view counters.
