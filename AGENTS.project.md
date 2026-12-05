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
- **Static storage:** `config.staticfiles.HashedStaticFilesStorage`.
- **Rich text:** django-ckeditor-5 (newsletter body, content blocks).
- **CI:** `.github/workflows/test.yml` on pushes and pull requests to `main` and `dev`: AGENTS.md check, pip-audit,
  ruff, migrations check, production `check --deploy`, the full suite on PostgreSQL 17, the committed-CSS check.
- **Ruff:** 0.17.4 (pinned in `requirements/development.txt`), `pyproject.toml`, line length 119, single quotes; E501 ignored (the formatter owns width) and Markdown
  excluded.
- **Vendored front-end files:** Alpine 3.15.8 (`static/js/alpine.min.js`), GLightbox 3.3.1
  (`static/vendor/glightbox-3.3.1/`).
- **Version:** `VERSION` file at the root.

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
| Feature branch → `main` by PR with CI | `dev` branch; `main` fast-forwards to `dev` through `scripts/release.sh` (checks, tests, Tailwind current; `--deploy` runs the server deploy over SSH, needs `SOHO_SSH=user@host`) | No CI until S3. **Temporary** — ends after the next release of `dev` to `main` (decided by James 2026-12-05); then feature branches go to `main` by pull request and `release.sh` is only for deploying | James, 2026-12-05 |

## Known gaps

Where the code doesn't follow `AGENTS.md` yet. Fix through `docs/plans/standards-alignment.md`; don't copy these
patterns into new code.

- **Staff portal templates use inline CSS with `var(--color-…)`** (about 190 `style` attributes with colours under
  `apps/staff/templates`). Convert to shared component classes (decided by James 2026-12-05); the old "all styles
  are inline CSS" staff-portal design decision is withdrawn.
- Tailwind 3 with `tailwind.config.js` (shared: v4 with `@theme`).
- Settings named `development.py` / `production.py`, no `test.py` (shared: `dev` / `test` / `prod`).
- Manifest storage is non-strict (`manifest_strict = False`); no test that `{% static %}` paths exist.
- `templates/gallery/index.html` is left over from the removed `apps.gallery` (no view renders it) and still loads
  GLightbox unpinned from a CDN. **Ask James** before deleting it.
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
