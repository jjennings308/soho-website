# Decisions

Who decided what, and when. Newest first. Decisions made before 2026-12-05 are recorded where they apply, with
their dates, in `docs/architecture/README.md` and the plans in `docs/plans/`.

## 2026-12-10 — Newsletter interests (James)

- People can tick what they want to hear about (Events, Weekly features, …) on the page the confirmation link opens,
  and change it later from a link in every newsletter. Staff pick each newsletter's audience by interest; the list of
  interests is staff-editable. A member who ticked nothing gets every newsletter, so nobody already on the list is
  cut off. Plan: `docs/plans/done/newsletter-interests.md`.

## 2026-12-09 — Production and staging are live (James)

- Production is https://sohopittsburgh.com (cutover 2026-12-09); staging is https://soho.tazcomputer.com, behind
  basic auth, deployed from any pushed branch with `scripts/stage.sh` and refreshed from production on demand.
  The plan is in `docs/plans/done/production-cutover.md`.

## 2026-12-08 — Production cutover and staging (James)

- Production moves to https://sohopittsburgh.com **in today's install** (`/var/www/soho`, its database and media);
  staging is a new clone at soho.tazcomputer.com on the same VPS. This replaces the 2026-12-06 entry below, which had
  today's install becoming staging. `docs/plans/done/production-cutover.md` is the one plan; `docs/plans/staging.md` is
  folded into it and removed.
- The `dev` branch stays retired: work goes on feature branches merged into `main` by PR; staging deploys any branch.
- Staging gets a plain copy of production's data and sends real mail redirected to James (two Deviations in
  `AGENTS.project.md`).

## 2026-12-06 — Shared standard v3 (James)

- `AGENTS.md` moves to web-standards v3: one plan per feature with a status line, design log and Next task; shipped
  plans go to `docs/plans/done/`. The day-availability banner plan is the first moved there.

## 2026-12-06 — Lighter cream backgrounds (James)

- The footer and the light panel surfaces (menu item pop-up, `surface-dark`) move from beige to a lighter cream in
  `static/css/theme.css`: `--color-footer-bg` `#ede8db` → `#f7f3ea`, `--color-bg-surface` / `-light` `#f5efe6` →
  `#faf6ef`, their `-raised` versions `#ede4d8` → `#f3ece1`. Cards and sections (`--color-bg-secondary`,
  `--color-bg-tertiary`) are unchanged.
- Social icons use each platform's brand colour (`--color-social-*`; PR #14).

## 2026-12-06 — Staging (James)

- ~~Superseded 2026-12-08 (above).~~ Staging waits for production's move to https://sohopittsburgh.com, which runs on the same VPS. Today's
  soho.tazcomputer.com install then becomes staging (behind its basic auth, with a disguised copy of production's
  data) instead of a second copy being built now. `docs/plans/staging.md` is rewritten for that.

## 2026-12-06 — S8 (James)

- The layer table describes the target; today's 20 violations are listed exceptions the check holds steady until
  `docs/plans/layers.md` removes them, rather than being fixed inside S8 (one step moves models between apps).
- `menu` may depend on `events` (game-day mode reads event days); `events` reusing `menu`'s CSV importer is an
  exception, fixed by moving the importer framework to `core`.

## 2026-12-06 — S6b (James)

- The 400 and 500 pages take the 403/404 look (light, the site's own stylesheet and fonts); their old dark page and
  Google Fonts are gone.
- Event-type colours are design tokens (`--color-event-*`), no longer hex values in `apps/events/models.py`.
- The last deprecated gallery templates (`templates/gallery/partials/grid.html`, `item_card.html`; nothing included
  them) deleted, decided by James 2026-12-06. The 400/500 redesign approved by James the same day.

## 2026-12-06 — S7 (James)

- SoHo's off-server backups copy ShareBucketList's set-up: nightly from popsicletoes.us, database and `media/`, 14
  daily / 8 weekly / 12 monthly, monthly restore drill on the dev machine.
- The whole site is still behind nginx basic auth; the deploy's check through nginx uses a root-only netrc file.
- SoHo has no scheduled jobs; scripts report through the shared `notify_admins` helper.

## 2026-12-05 — S6 (James)

- Staff portal colours live in `sp-*` classes in `static/src/input.css`; colours from records are drawn by
  templates in `apps/staff/templates/staff/components/`. A test enforces it.
- Colour schemes and site popups keep storing hex values staff pick: recorded as a deviation from "colour fields
  store token slugs".
- New plan phases: S6b (public page colours) and S6c (staff portal pages that scroll sideways on phones).

## 2026-12-05 — S5 (James)

- Tailwind 3 → v4 (`@tailwindcss/cli`), keeping the site's look: Tailwind 3's fixed line heights stay.

## 2026-12-05 — Settings shims removed (James)

- The server's `soho.service` now names `config.settings.prod`, so the `development.py` / `production.py` shims
  are deleted.

## 2026-12-05 — S4

- `dev` branch retired after the S3 release: feature branches go to `main` by pull request; `release.sh` only
  deploys (James, decided with S3).
- Settings renamed to `dev` / `test` / `prod`, with shims for the old names until the server's unit is updated.
- Static manifest storage is strict.
- The leftover `templates/gallery/index.html` (from the removed `apps.gallery`) deleted.

## 2026-12-05 — S3 (James)

- CI added (GitHub Actions on `main` and `dev`).
- Production packages with known vulnerabilities upgraded: Django 6.0.3 → 6.0.11, Pillow 12.1.1 → 13.0.0,
  sqlparse 0.5.5 → 0.6.1. Ruff pinned to 0.17.4, as in ShareBucketList.
- The `dev` + `release.sh` branching deviation ends after the next release of `dev` to `main`; then feature
  branches go to `main` by pull request.

## 2026-12-05 — S2 (James)

- Ruff ignores E501 (as in ShareBucketList) and the whole codebase was formatted in one commit.
- `node_modules/` is no longer tracked in git.
- GLightbox is vendored (3.3.1) instead of loaded unpinned from a CDN.

## 2026-12-05 — Shared standard v2 (James)

- This project follows the shared web standard (`AGENTS.md`, master copy in `jjennings308/web-standards`).
  Project facts, project-only rules, deviations and known gaps are in `AGENTS.project.md`. `CLAUDE.md` only
  imports the two files, so any coding agent gets the same rules.
- Feature specs and decision logs moved from `CLAUDE.md` to `docs/architecture/README.md`; plans moved to
  `docs/plans/`.
- Deviations kept: `python-decouple`; the `dev` branch with `scripts/release.sh` until CI exists (temporary).
- Staff portal inline colours: convert to shared component classes. The earlier "all styles are inline CSS"
  portal decision is withdrawn.
- Gaps to close rather than deviations: a staging site; a dependency-layer table with a check script.
- The full list of changes is in `docs/plans/standards-alignment.md`.
