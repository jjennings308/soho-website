# AGENTS.project.md — SoHo

Project facts, project-only rules, deviations from the shared standard (`AGENTS.md`, v3) and known gaps for
`jjennings308/soho-website`. Read `AGENTS.md` first; this file adds to it. Feature-level detail (menu, content,
media, banners, members, staff portal) is in `docs/architecture/README.md`, and plan status is in `docs/plans/`.

## Project facts

- **Site:** SoHo restaurant website — menus (full / game-day / promo), events, content pages, gallery, members and
  newsletter. Production https://sohopittsburgh.com (live since 2026-12-09); `soho.tazcomputer.com` serves the same
  install behind basic auth until it becomes staging.
- **Apps:** `core`, `content`, `media`, `menu`, `events`, `members`, `social`, `staff`.
  `apps/gallery/` is **deprecated — do not extend**.
- **Server:** VPS `209.46.125.163` (Ionos). App root `/var/www/soho/`, runs as `www-data`, service `soho.service`.
  `sohopittsburgh.com` is public; `soho.tazcomputer.com` is behind nginx basic auth. `deploy.sh` checks Gunicorn on
  `127.0.0.1:8000` and then nginx, as `SITE_URL`'s host (the basic-auth login in `/etc/soho/healthcheck.netrc`, root
  only, is used for hosts that need it). Deploy log
  `logs/deploy.log`; pre-migration dumps in `backups/pre-migrate/`. Details in `scripts/README.md`. Reference copies
  of the nginx site files and systemd units are in `deploy/` (`deploy/README.md`); the server's files are the live
  ones. `.env` files are private: production's `640` `www-data:www-data` (the nightly backup reads it as `james`, who
  is in the `www-data` group), staging's `600` (James, 2026-12-09).
- **Staging:** https://soho.tazcomputer.com, behind nginx basic auth (since 2026-12-09): `/var/www/soho-staging`,
  `soho-staging.service` on `127.0.0.1:8001`, database `soho_staging`, `config.settings.staging` (mail redirected
  to James and marked `[STAGING]`, banner, `noindex`, no analytics). Refreshed from production on demand. Setup
  and scripts: `scripts/README.md` (Staging), `deploy/`, `docs/plans/done/production-cutover.md`.
- **Mail:** errors through `apps.core.alerts.AlertEmailHandler`, script and job reports through
  `apps.core.job_mail.report` / `manage.py notify_admins`, both to `ADMIN_EMAIL` and from `SERVER_EMAIL` (production:
  the SMTP sender). Scheduled jobs: the daily purge of unconfirmed sign-ups (systemd timer, `deploy/systemd/`).
- **Mail provider:** production sends through SMTP2GO (`mail.smtp2go.com:587`, TLS) as `noreply@sohopittsburgh.com`;
  host and login live in the server's `.env` (James, 2026-12-08).
- **Backups:** nightly on popsicletoes.us (`scripts/backup_prod.sh`, systemd user timer `soho-backup`, 14 / 8 / 12
  retention), monthly restore drill on the dev machine (`scripts/restore_check.sh`).
- **Database:** PostgreSQL; the dev service for this project runs on port **5433**.
- **Time zone:** `America/New_York`.
- **Tailwind:** v4 with `@tailwindcss/cli` (npm). Source `static/src/input.css` — tokens in its `@theme` blocks (theme-variable
  colours in `@theme inline`; Tailwind 3's fixed line heights kept); built `static/dist/output.css` (committed).
  `npm run dev` watches; `npm run build` minifies.
- **Requirements:** `requirements/base.txt`, `development.txt`, `production.txt`.
- **Static storage:** `config.staticfiles.HashedStaticFilesStorage`, strict; `apps/core/tests/test_static_references.py`
  checks every `{% static %}` path exists.
- **Rich text:** django-ckeditor-5 (newsletter body, content blocks).
- **CI:** `.github/workflows/test.yml` on pushes and pull requests to `main` and `dev`: AGENTS.md check, pip-audit,
  ruff, migrations check, production `check --deploy`, the full suite on PostgreSQL 17, the committed-CSS check.
- **Ruff:** 0.17.4 (pinned in `requirements/development.txt`), `pyproject.toml`, line length 119, single quotes; E501 ignored (the formatter owns width) and Markdown
  excluded.
- **Vendored front-end files:** Alpine 3.15.8 (`static/js/alpine.min.js`), GLightbox 3.3.1
  (`static/vendor/glightbox-3.3.1/`).
- **Version:** `VERSION` file at the root.
- **Settings:** `config/settings/dev.py` / `test.py` / `prod.py`. `manage.py` defaults to `prod` (`test` for
  `manage.py test`); a git-ignored `.envrc` sets `config.settings.dev` (and `SOHO_SSH`) on the dev machine; the
  server's `soho.service` names `config.settings.prod`.
- **Branches and deploy:** feature branch → pull request into `main` once CI passes (the `dev` branch is retired,
  2026-12-05). `scripts/release.sh` only deploys: it checks your `main` matches GitHub, then runs
  `scripts/deploy.sh` on the VPS over SSH. `scripts/stage.sh <branch> [--refresh]` puts any pushed branch on
  staging (`scripts/README.md`, Staging).

## Project rules

- **Staff tiers** (`apps/staff/permissions.py`): Tier 2 = any `is_staff` user, read-only (GET); Tier 1 = `is_staff`
  and in the `Staff Manager` group, everything in the portal. Superusers above that.
- **Staff help:** topics and per-page tips in `apps/staff/help.py` and `staff/help.html`; each portal page has a "?"
  tip (`staff/partials/_page_tip.html`). Tests fail if a page has no tip or the two drift apart.
- **Content system:** editable copy lives in `ContentGroup` / `ContentSlot` / `ContentBlock`; components hold
  colours, images and layout. Colour fields store token slugs, except colour schemes (`ColorScheme`) and site
  popups (`SitePopup`), which store hex (see Deviations).
- **Staff portal components:** the `sp-*` classes in the Staff Portal section of `static/src/input.css` — layout
  (`sp-shell`, `sp-topbar`, `sp-content`), `sp-card`, `sp-btn` + `--primary` / `--gold` / `--outline` /
  `--danger` / `--sm`, `sp-pill--*`, `sp-table`, `sp-input` / `sp-select` / `sp-textarea` / `sp-label` /
  `sp-help`, `sp-alert--*`, `sp-tag--*`, `sp-grid-2` / `-3` / `-aside` (stack on phones), and text helpers (`sp-muted`, `sp-note`, `sp-meta`, `sp-empty`,
  `sp-eyebrow`, `sp-link`, `sp-card-link`), `sp-popover` (a `<details>` Details popup on a dashboard card). A colour that comes from a record is drawn by a template in
  `apps/staff/templates/staff/components/` (`color_swatch.html`, `color_token_sample.html`,
  `scheme_preset_button.html`). `apps/staff/tests/test_template_colours.py` fails on a `<style>` block or a
  colour in a `style` attribute anywhere else under `apps/staff/templates`.
- **Staff tables on phones:** a wide `sp-table` takes `sp-table--stack` (rows become labelled blocks below 768 px;
  each body cell carries `data-label` with its column header, the first cell is the title, the actions column has
  none); `sp-table--compact` puts the facts on one line for long lists. A table that stays a table scrolls inside
  its card (`overflow-x:auto`). Every portal page fits 390 px.
- **Confirming in the staff portal:** a button that deletes, sends or imports uses
  `staff/partials/_confirm_button.html` (asks inline, Yes / No). No browser `confirm()` or `alert()`; a test fails on
  either under `apps/staff/templates`. Script errors show on the page (e.g. the picker's footer message).
- **Public site styles:** components are the `@utility` blocks in `static/src/input.css` (`card`, `menu-item`,
  `site-nav`, `t-*` typography, `btn-*`); page pieces are the classes in its "Public site" section; tokens in its
  `@theme` blocks (event-type colours are `--color-event-*`, named by `Event.type_key`). Page templates hold no
  colours: `apps/core/tests/test_template_colours.py` fails on a `<style>` block, an inline colour (Alpine `:style`
  included) or a colour hover handler; emails, component templates and `templates/admin/` are exempt. Colours from
  records go through components (`menu/components/promo_colors.html` for promo schemes). Toggle looks with
  `:class`, not a string `:style` (that replaces the whole style attribute).
- **Menu colour rules and the design-system enforcement rules** in `docs/architecture/README.md` are binding.
- **Site-wide settings:** `SiteSettings` singleton, injected by context processor.
- **Media:** `apps/media` is the single library. Deleted files move to `media/gallery/deleted/`;
  `import_media_files` skips that folder. Future S3: Ionos, settings-only change.
- **Mailing list:** double opt-in; separate unsubscribe token. Production `DEFAULT_FROM_EMAIL` matches the SMTP
  user. The restaurant owner sends newsletters through a third party for now; if they later want to send from the
  site, Brevo through django-anymail is the planned swap (James, 2026-12-10).
- **Newsletter interests:** staff edit the list (`Interest`, hide rather than delete). A newsletter with interests goes
  to members who ticked one of them plus members who ticked nothing; a newsletter with none goes to everyone. Ticking
  nothing means every newsletter, and ticks for hidden interests are kept. Always get the audience from
  `apps.members.newsletter.audience()` (James, 2026-12-10).
- **After a Django upgrade**, if admin CSS looks wrong, run `collectstatic --clear` once and restart
  (an exception to "no `--clear`", run by James).
- **Site popups and sign-up sources** (plan `docs/plans/done/site-popups.md`, James 2026-12-11). Several popups can be
  live; the page offers at most 5 (`apps/core/popups.py`) and the browser shows **one per page view**, the first that
  qualifies (priority, then newest). Never on the `staff`, `admin` and `members` pages, the privacy, terms and
  accessibility pages, or error pages, and not for signed-in staff; a Staff Manager's `?popup_preview=<id>` shows one
  popup ignoring its dates and the visitor's history. A popup with `hide_from_subscribers` is a *subscribe popup*: it
  never opens for people with `soho_subscribed` and stops for good after 3 closes; any other popup still shows to
  subscribers, with its subscribe button or form hidden. `soho_subscribed` is set as soon as the form answers "Almost
  there" (before confirmation) and is never cleared. What the browser remembers per popup is `soho_popup_<id>` in
  `localStorage`. Every popup has its own `SignupSource` (`popup-<pk>`), created by a `members` signal, with the link on
  the source side so `core` never points up at `members`. `SoHoMember.source` is set only when the member is created
  and never overwritten. Anything that should happen when a sign-up is confirmed goes in
  `apps.members.newsletter.on_member_confirmed` (the hook for a future incentive). Every signup form carries a one-line
  consent note linking the privacy policy.
- **Availability markers on cards** are overlays and never change a card's size (James 2026-12-06). Exception:
  the Promotions menu card (`promo_card`) keeps its row bar (James 2026-12-07).

## Dependency layers

Imports and foreign keys only point down this table; an app may depend on its own layer only where listed. The staff
portal is the top layer and may use anything. Enforced by `scripts/check_layers.py` (imports, in CI) and
`apps/core/tests/test_layers.py` (imports and foreign keys, in the suite).

| Layer | Apps | May depend on |
|---|---|---|
| 0. Base | `core` | Django and third-party packages only |
| 1. People | `members` | `core` |
| 2. Library and content | `media`, `content` | layers 0–1 |
| 3. Menus and events | `events`, `menu` | layers 0–2; within the layer `menu` → `events` (game-day mode reads event days) |
| 4. Social | `social` | layers 0–3 |
| 5. Staff portal | `staff` | anything |

`config` sits outside the table; every app lives in `apps/` with its `label` pinned. The 20 places that break the
table today are listed in `KNOWN_EXCEPTIONS` in `scripts/check_layers.py` with their reasons: `core` still holds the
site's own pages, banners and popups (which point at `content` and `media`), `events` reuses `menu`'s CSV importer
framework, and some tests in lower apps import the staff manager group's name. `docs/plans/layers.md` removes them; the
check fails on any new violation and on a listed one that has gone, so the list only shrinks. Never use the concrete
`User`; use `settings.AUTH_USER_MODEL` or `get_user_model()`.

## Deviations

| Shared rule | What SoHo does | Why | Decided |
|---|---|---|---|
| `python-dotenv` for settings | `python-decouple` (`config()`) | Already in place; switching is churn for no gain | James, 2026-12-05 |
| Colour fields store token slugs | `ColorScheme` and `SitePopup` colours are hex values staff pick; the staff portal draws them through `staff/components/` templates and the public site through its components | Seasonal and team palettes are data staff choose, not design tokens | James, 2026-12-05 |
| Staging mail goes to the console | Staging sends real mail through its own SMTP2GO user, with a backend that redirects every recipient to James and prefixes `[STAGING]` | The client QA's the real emails (confirmations, inquiries) without any customer or the restaurant receiving them; production's SMTP credentials are never on staging | James, 2026-12-08 |
| Staging gets disguised copies of production data | Staging is refreshed with a plain copy of production's database and media | Client QA reviews the real content; staging is behind basic auth, `noindex`, and mail never leaves for anyone but James | James, 2026-12-08 |

## Known gaps

Where the code doesn't follow `AGENTS.md` yet. Fix through `docs/plans/standards-alignment.md`; don't copy these
patterns into new code.

- **The staff inquiries table is about 60 px wider than a 1280 px desktop** (it stacks on phones; on desktop the page
  scrolls sideways a little).
- **No restore drill recorded yet:** the first one is due once the backup machine has a backup (`scripts/README.md`).
- **20 known layer exceptions** (see Dependency layers): removed by `docs/plans/layers.md`.
- `apps/core/utils.py` is a catch-all helper module (`get_banner()`, `get_panel_side()`); it splits in layers plan step 2.
