# Standards alignment

Status: S1 built (branch `standards-v2-phase1` off `dev`, PR #1); S2 built (branch `standards-v2-s2`, awaiting
review). Brings the code in line with
shared web standard v2 (`AGENTS.md`). Source: **Known gaps** in `AGENTS.project.md`. One branch per phase, in
order; stop at the end of each phase. Remove a gap from `AGENTS.project.md` when its phase is merged.

## S1 — Agent files and docs (done on the branch)

`AGENTS.md` (shared v2), `AGENTS.project.md`, `CLAUDE.md` as an import shim; specs to `docs/architecture/README.md`;
plans to `docs/plans/`; `docs/decisions.md` started; references in code comments, tests' docstrings, CSS comments
and plans updated.

## S2 — Repository hygiene and quick fixes (built on the branch)

- ~~Load Alpine from the vendored file~~ — it already was (the CDN line sits in a `{% comment %}`). The unpinned
  CDN load was GLightbox on the gallery page: vendored 3.3.1 instead.
- Ruff: E501 ignored and Markdown excluded (as in ShareBucketList); `ruff format` + safe fixes in one
  formatting-only commit; the last findings fixed by hand, including a `NameError` in `load_soho_menu`.
- Remove `node_modules/` from git (it is already in `.gitignore`).
  Nothing at runtime used it, so nothing needed copying first.
- Still open: the leftover `templates/gallery/index.html` (**Ask James**) and the Google Fonts on the 400/500 pages.

## S3 — CI

GitHub Actions on pushes and pull requests to `main` (and `dev` while the deviation lasts): `pip-audit`, ruff,
`makemigrations --check`, `check --deploy`, the full suite on PostgreSQL, the committed-CSS check, and the
`AGENTS.md` version check. When it is green, end the `dev` / `release.sh` deviation: feature branches → `main` by
pull request.

## S4 — Settings

Rename `development.py` / `production.py` to `dev.py` / `prod.py`, add `test.py` (`manage.py test` uses it).
Update `.envrc`, systemd unit, `deploy.sh`, `release.sh` and docs. **Ask James** to update the server unit (sudo).
Strict manifest storage plus a test that every `{% static %}` path exists.

## S5 — Tailwind v4

Upgrade from Tailwind 3 to v4; move `tailwind.config.js` tokens into an `@theme` block; check every page.

## S6 — Staff portal colours

Convert the inline `style` colours under `apps/staff/templates` (about 190) to shared component classes; add a
test that portal and page templates carry no colours. Check each portal page on a phone.

## S7 — Errors, jobs and deploy

Scrubbed error-email handler (no locals, POST data, cookies or headers; one email per error per hour) and one
job-email helper to `ADMINS`. `deploy.sh`: `pg_dump` before `migrate`, prune old hashed static files, health
check through nginx as well. Off-server backups with a monthly restore drill.

## S8 — Layers and staging

Write the dependency-layer table into `AGENTS.project.md` and a `scripts/check_layers.py` run by the tests.
Plan a staging site (its own plan: server, database, basic auth, data copy with personal data disguised).

## S9 — Small code tidy-ups

Split `apps/core/utils.py` by purpose when touched.
