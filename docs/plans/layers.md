# Dependency layers: removing the known exceptions

Status: planned (S8, 2026-12-06). Steps 1 and 3 are small; step 2 moves models between apps and needs James's
approval before it starts (**Ask James**).

The layer table is in `AGENTS.project.md` (Dependency layers); `scripts/check_layers.py` enforces it for imports and
foreign keys. It lists 20 known exceptions (`KNOWN_EXCEPTIONS`), each naming the step below that removes it; the check
fails on any new violation and on an exception that no longer happens, so the list only shrinks.

## Step 1 — the CSV importer framework moves to core (2 exceptions)

`apps/events/importers.py` builds on `apps/menu/importers.py` (`Kind`, `Column`, `CellError`, `CLEAR`, parsing and
preview helpers). That framework isn't about menus: it is the site's one CSV import system (AGENTS.md, CSV import).
Move the generic part to `apps/core/csv_import.py`; `menu` and `events` both import it from there and keep only their
own kinds. No database change. Removes `apps/events/importers.py -> menu` and its test's.

## Step 2 — core's site-level parts move up (14 exceptions)

`core` is two things today: the base every app builds on (abstract models, `SiteSettings`, `ColorScheme`, alerts, job
mail, template checks, helpers) and the site itself (home and about pages, the context processor that reads menus,
`Banner`, `BannerImage`, `PanelSide`, `SitePopup`, which point at `content` and `media`). Split them: a new top-layer
app (**Ask James** for the name; `site` would shadow Python's `site` module, so perhaps `pages`) takes:

- the views, URLs and templates for the home, about and other site pages, the context processor that reads menus, and
  the banner and panel helpers in `apps/core/utils.py` (`get_banner()`, `get_panel_side()`; this also splits that
  catch-all module, a known gap);
- the models `Banner`, `BannerImage`, `PanelSide`, `SitePopup` (and their admin), moved without moving data: their
  tables keep their names (`db_table`), and the move is a pair of migrations using `SeparateDatabaseAndState`, so the
  database sees no change. Checked with `sqlmigrate` (no SQL) and against a restored production backup before merging;
- the tests that go with them (`test_home_*`, `test_opening_hours`).

Done in phases on separate branches (models first, then views and URLs), each deployed on its own. **Ask James**
before starting: it's the largest change in the standards work.

## Step 3 — the staff manager group's name moves to core (4 exceptions)

Tests in `core`, `events` and `members` import `MANAGER_GROUP` from `apps.staff.permissions` to sign in a manager.
Move the constant to `apps/core/permissions.py` (or `core.constants`), with `staff.permissions` re-exporting it, so lower
apps' tests don't reach up. No behaviour change.
