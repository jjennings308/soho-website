# Standards alignment

Status: S1–S7 merged and released; S8 built (branch `standards-v2-s8`, awaiting review, 2026-12-06).

## S1 — Agent files and docs (merged)

`AGENTS.md` (shared v2), `AGENTS.project.md`, `CLAUDE.md` as an import shim; specs to `docs/architecture/README.md`;
plans to `docs/plans/`; `docs/decisions.md` started; references in code comments, tests' docstrings, CSS comments
and plans updated.

## S2 — Repository hygiene and quick fixes (merged)

- ~~Load Alpine from the vendored file~~ — it already was (the CDN line sits in a `{% comment %}`). The unpinned
  CDN load was GLightbox on the gallery page: vendored 3.3.1 instead.
- Ruff: E501 ignored and Markdown excluded (as in ShareBucketList); `ruff format` + safe fixes in one
  formatting-only commit; the last findings fixed by hand, including a `NameError` in `load_soho_menu`.
- Remove `node_modules/` from git (it is already in `.gitignore`).
  Nothing at runtime used it, so nothing needed copying first.
- The leftover `templates/gallery/index.html` was deleted in S4, approved by James. (The Google Fonts on the 400/500
  pages and the last two `templates/gallery/partials/` went in S6b.)

## S3 — CI (merged)

Built: `.github/workflows/test.yml` (on `main` and `dev`). pip-audit found known vulnerabilities in the production
requirements (Django 6.0.3, Pillow 12.1.1, sqlparse 0.5.5); with James's OK (2026-12-05) they move to Django 6.0.11, Pillow
13.0.0 (ShareBucketList's version) and sqlparse 0.6.1, and the full suite passes on them. Ruff is pinned to 0.17.4
(ShareBucketList's version; the codebase is already clean with it).


GitHub Actions on pushes and pull requests to `main` (and `dev` while the deviation lasts): `pip-audit`, ruff,
`makemigrations --check`, `check --deploy`, the full suite on PostgreSQL, the committed-CSS check, and the
`AGENTS.md` version check. When it is green, end the `dev` / `release.sh` deviation: feature branches → `main` by
pull request.

## S4 — Settings (merged)

Rename `development.py` / `production.py` to `dev.py` / `prod.py`, add `test.py` (`manage.py test` uses it).
Update `.envrc`, systemd unit, `deploy.sh`, `release.sh` and docs. **Ask James** to update the server unit (sudo).
Strict manifest storage plus a test that every `{% static %}` path exists.

Built: `dev.py` / `prod.py` (renamed) and a new `test.py` (MD5 hasher, mail in memory); `manage.py` defaults to
`prod`, `test` for `manage.py test`; `wsgi.py` / `asgi.py` name `prod`. `development.py` / `production.py` stay as
one-line shims so the server keeps working before its unit changes. CI and docs use the new names. Strict manifest
storage and `apps/core/tests/test_static_references.py` (every path already existed). The `dev` + `release.sh`
deviation ended with the S3 release: `release.sh` now only deploys `main`.

## S5 — Tailwind v4 (merged)

Upgrade from Tailwind 3 to v4; move `tailwind.config.js` tokens into an `@theme` block; check every page.

Built with Tailwind's upgrade tool (`npx @tailwindcss/upgrade`), then fixed by hand: colours that point at
theme.css variables go in `@theme inline` (otherwise each variable referred to itself); Tailwind 3's fixed `text-*`
line heights restored (v4's ratios shrank headings whose size a page overrides); the browser's "Choose File" button
restored. Checked by screenshotting 44 pages at desktop and phone width before and after on seeded data: all
identical except the file inputs on the staff CSV-import and media-upload pages (6 px shorter) and the home
page's randomly chosen promo item.

## S6 — Staff portal colours (merged)

Convert the inline `style` colours under `apps/staff/templates` (about 190) to shared component classes; add a
test that portal and page templates carry no colours. Check each portal page on a phone.

Built: about 200 inline colour styles and the 13 `<style>` blocks (about 80 more colour lines) moved into the Staff
Portal section of `static/src/input.css` as `sp-*` helper classes and the pages' own classes (`ip-*`, `pk-*`,
`mi-*`, `cr-*`, `help-*`, `login-*` …); `staff/menu/_item_styles.html` (only a `<style>` block) deleted. Colours
that come from records (colour scheme and popup swatches, the popup form's scheme buttons, the colour reference
page's token samples) are drawn by `apps/staff/templates/staff/components/`. The media library and reviews pages
showed every flash message twice (their own copy plus `staff/base.html`'s); their copies are gone.
`apps/staff/tests/test_template_colours.py` covers the staff templates; public templates follow in S6b.

Checked by screenshotting 44 portal pages (seeded data, including the import preview) at desktop and phone width
before and after: identical except the popup form, whose colour fields no longer push the page wider than a phone;
the "(optional)" notes on the popup form, now the mid-grey every other form uses; and the "Featured" tag on the
menu items list, now outlined like the other tags (1 px). Each portal page was checked on a phone: ten already
scrolled sideways before S6 (S6c).

## S6b — Public page colours (merged)

Convert the inline colours in the public templates (about 500 lines across 55 templates; emails and component
templates are allowed and are part of that count) the same way, and extend the test to page templates. Screenshot
every public page before and after.

Built: the 261 inline colour styles in 36 page templates became classes in a new "Public site" section of
`static/src/input.css` (one class per distinct style, values unchanged; ~180 classes), plus:
- six `<style>` blocks moved there too (menu item modal, gallery, navigation, base; 400 and 500 rebuilt);
- 28 inline hover handlers became `:hover` rules;
- template-driven colours became state classes (`is-invalid`, `is-active`, `is-today`, `cal-day--outside`, the
  `tone-*` / `text-tone-*` menu section tones);
- promo scheme colours go through `menu/components/promo_colors.html`;
- the events calendar's type colours moved from Python (`Event.TYPE_COLORS`, `Event.color`) to `--color-event-*`
  tokens, chosen by the new `Event.type_key`;
- the 400 and 500 pages use the site stylesheet and the 403/404 look (light, the site's fonts) instead of their own
  dark page with Google Fonts.

Bugs found and fixed on the way: the event inquiry form's Send button and the calendar's Calendar/Agenda toggle were
unstyled on the live site (a string Alpine `:style` replaced their whole style attribute); gallery captions never
showed on hover (the rule named a `.gallery-card` class nothing had).

`apps/core/template_checks.py` holds the colour patterns; `apps/core/tests/test_template_colours.py` covers the public
templates (emails, components and `templates/admin/` exempt) and the staff test uses the same patterns.

Checked by screenshotting 26 public pages and 7 interactive states (phone menu, Menu dropdown, contact and inquiry
modals, site popup, menu item modal, subscribe error, cookie banner) at 1280 and 390 px before and after: identical
except the fixes above, the rebuilt 400/500 pages, and differences from the home page's random featured item and the
social page's open/closed clock.

## S6c — Staff portal on phones (merged)

Make the ten portal pages that scroll sideways at 390 px fit: dashboard, events, inquiries, media edit, menu items,
picture picker, newsletter, popups, reviews, settings (mostly wide tables).

Built: the seven wide tables (events, inquiries, menu items, newsletter, popups, reviews, colour schemes on
Settings) take `sp-table--stack`. Below 768 px each row becomes a block: the first cell is its title and the others
are labelled from their column (`data-label` on each cell). Menu items also take `sp-table--compact` (the short
facts on one line, Edit beside the name), so the 171-item list stays about as long as before. The dashboard's and
media edit's fixed grids use `sp-grid-3` and the new `sp-grid-aside`, which stack on phones. The picture picker
already fitted in its dialog (only the fragment opened on its own was wide). Desktop screenshots of all 44 portal
pages are unchanged; every portal page now fits 390 px. `StackedTableTests` checks each stacked cell's label
matches its column.

## S6d — Inline confirmation instead of browser dialogs (merged)

Found during S6c: the portal used the browser's `confirm()` on 13 buttons in nine templates and `alert()` twice.
Built: `staff/partials/_confirm_button.html` (Alpine; the first click shows the question with Yes / No and moves
focus to No; Yes submits the same form; without JavaScript the button submits straight away). Used for every
delete, the newsletter Send, and the Google, Yelp and disk imports. The two `alert()` calls (adding items to a menu,
adding pictures to an item) now show their message in the picker's footer. The question wraps within the buttons'
width, so asking never widens a table. `InlineConfirmTests` fails on `confirm(` or `alert(` in staff templates.
Checked in a browser: ask, No, Yes (deletes), no dialogs and no script errors on the pages touched.

## S7 — Errors, jobs and deploy (merged)

Scrubbed error-email handler (no locals, POST data, cookies or headers; one email per error per hour) and one
job-email helper to `ADMINS`. `deploy.sh`: `pg_dump` before `migrate`, prune old hashed static files, health
check through nginx as well. Off-server backups with a monthly restore drill.

Built (ported from ShareBucketList where it already existed):
- `apps/core/alerts.py` (`AlertEmailHandler`, flood guard in a small file cache) replaces `AdminEmailHandler` in
  prod.py. Production now sets `SERVER_EMAIL` to the SMTP sender: before, error emails went out as Django's default
  `root@localhost`, which the provider very likely refused.
- `apps/core/job_mail.py` (`report()`) and `manage.py notify_admins`; `scripts/lib/soho_common.sh` (`fail`,
  `soho_notify`). SoHo has no scheduled jobs; `backup_prod.sh` is the first user.
- `/healthz/` (200 when the database answers, 503 otherwise).
- `deploy.sh`: when migrations are pending, a `pg_dump` to `backups/pre-migrate/` (newest 10) before `migrate`, named
  in the rollback message; health check of Gunicorn (home, `/healthz/`) and then nginx (home, stylesheet,
  `/healthz/`) with the basic-auth login from `/etc/soho/healthcheck.netrc`; `manage.py prune_static` (hashed files
  the manifest no longer lists, older than a week) after a good deploy.
- `scripts/backup_prod.sh` + `deploy/backup/soho-backup.{service,timer}` on popsicletoes.us, like ShareBucketList's
  (database and `media/`, 14 daily / 8 weekly / 12 monthly); `scripts/restore_check.sh` monthly on the dev machine.
  Set-up steps in `scripts/README.md`.

Checked: tests for the handler (nothing private mailed, one email per error per hour, prod wiring and sender), job
mail, `notify_admins`, `prune_static` and `/healthz/`. `deploy.sh`'s dump, retention and both health checks (through
`sudo` with a netrc login) exercised against the local database and dev server. `backup_prod.sh` run end to end twice
against a stand-in production (real `pg_dump`, `rsync` hard links, retention, `--check`, the failure path). The
drill's restore, migration check and row counts run against local Postgres (Docker Hub isn't reachable from the
build machine, so the container start itself is SBL's unchanged code). Not checkable here: the real VPS and nginx,
the backup machine, and mail delivery: James's first deploy and backup run do that.

## S8 — Layers and staging (built on the branch)

Write the dependency-layer table into `AGENTS.project.md` and a `scripts/check_layers.py` run by the tests.
Plan a staging site (its own plan: server, database, basic auth, data copy with personal data disguised).

Built: the layer table (six layers, from what the apps really import and point at) in `AGENTS.project.md`;
`scripts/check_layers.py`, ported from ShareBucketList and extended to check foreign keys (a string reference such as
`'media.MediaItem'` isn't an import) and to carry the 20 current violations as `KNOWN_EXCEPTIONS`, each with its
reason; a CI step and `apps/core/tests/test_layers.py` (the suite checks foreign keys too). Two plans:
`docs/plans/layers.md` removes the exceptions in three steps (the CSV importer framework to `core`; `core`'s site
pages, banners and popups to a new top-layer app, which moves models and so waits for James; the staff group name to
`core`), and `docs/plans/done/production-cutover.md` (formerly `staging.md`) sets up staging on the same VPS.

## S9 — Small code tidy-ups

Split `apps/core/utils.py` by purpose when touched.
