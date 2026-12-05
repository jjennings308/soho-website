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
- **Tailwind:** npm + Tailwind CLI. Source `static/src/input.css`; built `static/dist/output.css` (committed).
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
  `manage.py test`); a git-ignored `.envrc` sets `config.settings.dev` (and `SOHO_SSH`) on the dev machine.
  `development.py` / `production.py` are one-line shims for the old names until the server's systemd unit and every
  `.envrc` use the new ones.
- **Branches and deploy:** feature branch → pull request into `main` once CI passes (the `dev` branch is retired,
  2026-12-05). `scripts/release.sh` only deploys: it checks your `main` matches GitHub, then runs
  `scripts/deploy.sh` on the VPS over SSH.

## Project rules

- **Staff tiers** (`apps/staff/permissions.py`): Tier 2 = any `is_staff` user, read-only (GET); Tier 1 = `is_staff`
  and in the `Staff Manager` group, everything in the portal. Superusers above that.
- **Staff help:** topics and per-page tips in `apps/staff/help.py` and `staff/help.html`; each portal page has a "?"
  tip (`staff/partials/_page_tip.html`). Tests fail if a page has no tip or the two drift apart.
- **Content system:** editable copy lives in `ContentGroup` / `ContentSlot` / `ContentBlock`; components hold
  colours, images and layout. Colour fields store token slugs; colour schemes are `ColorScheme` records.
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

## Known gaps

Where the code doesn't follow `AGENTS.md` yet. Fix through `docs/plans/standards-alignment.md`; don't copy these
patterns into new code.

- **Staff portal templates use inline CSS with `var(--color-…)`** (about 190 `style` attributes with colours under
  `apps/staff/templates`). Convert to shared component classes (decided by James 2026-12-05); the old "all styles
  are inline CSS" staff-portal design decision is withdrawn.
- Tailwind 3 with `tailwind.config.js` (shared: v4 with `@theme`).
- The server's systemd unit may still name `config.settings.production` (works through the shim). **James:** switch
  it to `config.settings.prod`; then the two shims can go.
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
