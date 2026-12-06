# AGENTS.project.md — SoHo

Project facts, project-only rules, deviations from the shared standard (`AGENTS.md`, v2) and known gaps for
`jjennings308/soho-website`. Read `AGENTS.md` first; this file adds to it. Feature-level detail (menu, content,
media, banners, members, staff portal) is in `docs/architecture/README.md`, and plan status is in `docs/plans/`.

## Project facts

- **Site:** SoHo restaurant website — menus (full / game-day / promo), events, content pages, gallery, members and
  newsletter. Production https://soho.tazcomputer.com.
- **Apps:** `core`, `content`, `media`, `menu`, `events`, `members`, `social`, `staff`.
  `apps/gallery/` is **deprecated — do not extend**.
- **Server:** VPS `209.46.125.163` (Ionos). App root `/var/www/soho/`, runs as `www-data`, service `soho.service`.
  Health check hits Gunicorn on `127.0.0.1:8000` (nginx has basic auth on staff preview). Deploy log
  `logs/deploy.log`.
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
  `scripts/deploy.sh` on the VPS over SSH.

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
  `sp-eyebrow`, `sp-link`, `sp-card-link`). A colour that comes from a record is drawn by a template in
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
- **Menu colour rules and the design-system enforcement rules** in `docs/architecture/README.md` are binding.
- **Site-wide settings:** `SiteSettings` singleton, injected by context processor.
- **Media:** `apps/media` is the single library. Deleted files move to `media/gallery/deleted/`;
  `import_media_files` skips that folder. Future S3: Ionos, settings-only change.
- **Mailing list:** double opt-in; separate unsubscribe token. Production `DEFAULT_FROM_EMAIL` matches the SMTP
  user; Brevo through django-anymail is the planned later swap.
- **After a Django upgrade**, if admin CSS looks wrong, run `collectstatic --clear` once and restart
  (an exception to "no `--clear`", run by James).

## Deviations

| Shared rule | What SoHo does | Why | Decided |
|---|---|---|---|
| `python-dotenv` for settings | `python-decouple` (`config()`) | Already in place; switching is churn for no gain | James, 2026-12-05 |
| Colour fields store token slugs | `ColorScheme` and `SitePopup` colours are hex values staff pick; the staff portal draws them through `staff/components/` templates and the public site through its components | Seasonal and team palettes are data staff choose, not design tokens | James, 2026-12-05 |

## Known gaps

Where the code doesn't follow `AGENTS.md` yet. Fix through `docs/plans/standards-alignment.md`; don't copy these
patterns into new code.

- **Public page templates carry inline colours** (about 500 lines across 55 templates outside the staff portal;
  emails and component templates are allowed and are part of that count). Convert like the portal (plan S6b).
- **The staff inquiries table is about 60 px wider than a 1280 px desktop** (it stacks on phones; on desktop the page
  scrolls sideways a little).
- The 400 and 500 pages load fonts from Google Fonts; the site's own pages don't. Vendor them or drop them.
- `deploy.sh`: no `pg_dump` before `migrate`, no pruning of old hashed files, health check only against Gunicorn
  (not through nginx).
- Errors go through Django's `AdminEmailHandler` (includes request details); shared rule is a scrubbed handler
  rate-limited per error. No shared job-email helper.
- No off-server backups or restore drill recorded.
- No staging site (gap to close, decided by James 2026-12-05).
- No dependency-layer table or layer-check script (gap to close, decided by James 2026-12-05).
- `apps/core/utils.py` is a catch-all helper module (`get_banner()`, `get_panel_side()`); split by purpose when
  touched.
