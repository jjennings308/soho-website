# AGENTS.md — Web Project Standards

Standard practices for Django web projects. This file is shared across projects and applies to any
coding agent (Claude Code, Codex, Cursor, …). Project-specific details (apps, models, feature specs,
server names) live in the project's own docs, not here. Placeholders: `<project>` is the project's
short name; `<app>` is a Django app.

## Technology

- Python 3.13, Django 6, PostgreSQL (in every environment, including dev and tests — no SQLite).
- Tailwind CSS 3 built with its CLI, and Alpine.js. No webpack or other JavaScript bundler.
- Gunicorn behind Nginx on a VPS, run by a systemd service as `www-data`.
- `python-decouple` for settings from `.env`; `ruff` for linting and formatting (config in `pyproject.toml`).
- Rich text: django-ckeditor-5. Images: Pillow.

## How to work

- Make small, focused changes to existing files. Don't refactor or reformat unrelated code.
- Large features get a written plan in `docs/` first, split into phases. Build one phase at a time and stop
  for approval at the end of each phase.
- If a plan, the docs and the code disagree, stop and ask rather than picking one.
- Run the checks (tests, missing-migration check, Tailwind build) before asking to commit. **Ask before
  committing**, before adding a dependency, and before deleting data, records or files.
- When a feature is built or a decision is made, update the project's docs (decision log + implementation
  notes) so the next session knows. Record who decided and the date.
- Grep the whole codebase before renaming or removing anything (fields, templates, URL names, settings).
- If something can't be verified here (e.g. browser-side JavaScript without a real browser), say so in the
  notes instead of claiming it works.

## Project layout

```
config/                 # project package
    settings/base.py    # shared settings
    settings/development.py
    settings/production.py
    staticfiles.py      # static storage + collectstatic ignore rules
    urls.py
apps/<app>/             # every Django app lives under apps/
    models.py views.py forms.py urls.py admin.py
    services.py         # multi-step actions (see Where code goes)
    templates/<app>/    # app templates, namespaced
    templatetags/
    management/commands/
    tests/              # test_<area>.py files
templates/              # site-wide templates: base.html, partials/, components/
static/src/input.css    # Tailwind source (never served)
static/dist/output.css  # built CSS (committed)
scripts/release.sh      # local: checks + push dev → main (+ optional deploy)
scripts/deploy.sh       # server: deploy main
docs/                   # plans and specs
requirements/base.txt development.txt production.txt
```

## Settings and environment

- Settings are split: `base.py` → `development.py` / `production.py`, chosen by `DJANGO_SETTINGS_MODULE`.
  `manage.py` and `wsgi.py` default to production; dev machines set development.
- Use `direnv` on dev machines: a `.envrc` at the project root exports
  `DJANGO_SETTINGS_MODULE=config.settings.development` (run `direnv allow` once).
- All secrets and per-machine values come from `.env` via decouple's `config()`. `.env` is never committed.
  Keep `.env.example` up to date with every variable, a comment on what it's for, and no real values.
- `SECRET_KEY` has no fallback in production. `DEBUG` is always off in production.
- **Do not modify production settings** without being asked.
- Time zone: set `TIME_ZONE` to the business's zone with `USE_TZ = True`. Store UTC; in code and templates
  use `timezone.localdate()` / `timezone.localtime()`, never `date.today()` or naive datetimes.

## Static files and CSS

- **Tailwind runs only on dev machines.** `npm run dev` watches; `npm run build` makes the minified
  `static/dist/output.css`. **Commit the built CSS** — production never runs npm or Node.
- **Production runs `collectstatic`**, which copies committed files into `STATIC_ROOT` (served by Nginx) and,
  via a `ManifestStaticFilesStorage` subclass, writes content-hashed copies (`output.<hash>.css`). `{% static %}`
  links to the hashed name, so every deploy busts browser caches. Never add `?v=` query strings.
- The manifest storage is non-strict: a missing file logs a warning and falls back to the plain name instead
  of a 500.
- Exclude the Tailwind source (`static/src/`) from `collectstatic`. Don't commit `STATIC_ROOT`.
- The release script rebuilds Tailwind and refuses to release if the committed `output.css` is out of date.
- Vendor small JS libraries (e.g. `static/js/alpine.min.js`) rather than loading from a CDN when practical.

## Templates and design system

- **Colours are design tokens**: CSS custom properties (`--color-bg-primary`, `--color-text-heading`, …) in one
  theme file, exposed to Tailwind through `tailwind.config.js`. Admin-editable colour fields store token slugs
  (`bg-primary`), never hex values.
- **Page templates never contain colours.** No `style="color:…"`, `background-color`, hex codes or
  `var(--color-…)` in page templates. Colour and presentation live in reusable component templates
  (`templates/components/…`) driven by model fields. Structural layout (grid, flex, padding) may appear in pages.
- If a component can't do what a page needs, extend the component — don't work around it inline. Ask if unsure.
- Check before committing: `grep -n "background-color\|color:\|var(--color-" templates/<page>.html` should
  return nothing for page templates. Document any deliberate exception with a template comment.
- Use the shared button classes (`btn btn-primary`, `btn btn-secondary`, `btn btn-ghost`). Never inline-style a button.
- Keep business logic out of templates: compute in views, model methods/properties or template tags. Put
  repeated query logic (e.g. "pick a random active image") in a model property or helper, not the template.
- Separate content from presentation: editable copy lives in content models (slots/blocks); display components
  hold colours, images and layout, so the same content can appear in different components.
- Use `display_name`-style fields for public labels and keep `name` as the internal identifier.
- Mobile-first, accessible markup: alt text on images, real `<button>`s for actions, `loading="lazy"` on grids.

## Alpine.js and front-end behaviour

- Define page behaviour as plain global functions (`function itemPage() { return {...} }`) used with
  `x-data="itemPage()"`. Don't use `alpine:init` listeners.
- Partial updates: forms post with `fetch()` (send the CSRF token and an `X-Requested-With: fetch` header); the
  view returns a re-rendered partial that replaces the section. Without that header the same view redirects
  with a flash message, so everything still works without JavaScript.
- Never use browser `alert()` / `confirm()` dialogs. Confirm destructive actions inline ("Remove? Yes / No").
- Warn on leaving a page with unsaved form changes (`beforeunload`), comparing against a snapshot taken on load.
- Remember UI state (open sections, dismissed popups) in `sessionStorage` unless it must persist longer.

## Django code

- Follow Django's own conventions and best practices unless this file says otherwise.
- Use clear, meaningful names for variables, functions, classes and URLs; no one-letter names outside short
  loops and comprehensions.
- Write reusable code and don't duplicate functionality: before adding a helper, template or query, look for an
  existing one and extend it.
- Use the Django ORM. Raw SQL only with a stated reason (e.g. a query the ORM can't express or a measured
  performance need), always parameterised, never built from user input with string formatting.

### Where code goes

- **Views handle the request only:** read input, call a form or a service, choose the response. No business
  logic in views or templates.
- **Data-integrity rules stay on the model** (`clean()`, `save()`, constraints) — e.g. "only one primary
  image", "an open day needs both times". They must hold however the data changes (admin, shell, imports),
  so they can't live only in a service.
- **Simple questions about one record are model methods or properties** — e.g. `is_currently_active`,
  `available_days_display`.
- **Multi-step actions with side effects go in `apps/<app>/services.py`** as plain functions — anything that
  touches several models, sends email, calls an outside API or writes an audit trail (send a newsletter,
  import a CSV, confirm a booking). Views, admin actions and management commands call the same function.
- Small shared helpers that aren't actions (formatters, query helpers) go in a module named for what they do,
  not a catch-all `utils.py`.

### Patterns

- Class-based views by default. Use POST/redirect/GET after every successful form submit.
- Validation lives in models (`clean()`) and ModelForms; don't re-implement it in views. Imports and other
  bulk paths validate through the same ModelForms, so every path obeys the same rules.
- Save multi-part forms (form + formsets) together in one `transaction.atomic()` only if all are valid;
  otherwise re-render with errors and the user's typed values.
- Common base models: `TimeStampedModel` (`created_at`, `updated_at`); a scheduled base (`is_active`,
  `active_from`, `active_until`, `.objects.active()`, `is_currently_active`). Inherit from them.
- "Only one may be X" rules (one default, one role holder, one primary image) are enforced in the model's
  `save()`, which demotes the previous holder. Logic that must apply everywhere (admin, commands, shell)
  belongs in the model, not in admin `save_model()` or a view.
- Slugs are generated from the name (with `-2`, `-3` on collision) and **never change on rename** — they are
  stable IDs for URLs, imports and exports.
- Use `.filter(...).first()` (returns `None`) rather than `.get()` where a missing record is a normal state,
  and make templates handle `None`.
- Avoid N+1 queries: `select_related` / `prefetch_related`, and annotate counts in list views.
- Use `on_delete=PROTECT` for references to shared assets (media, colour schemes) and show a clear message
  listing what uses it when deletion is blocked. Use `SET_NULL` for optional links.
- Site-wide values (contact details, feature switches, embed URLs) live in a singleton settings model,
  injected into templates by a context processor. Make context processors lazy where they query.
- Preserve the user's place: pass `?next=` from list pages to edit pages and return there after save/cancel
  (validate it as a local URL).
- Prefer deactivating (`is_active=False`) over deleting. Deleting user-visible files moves them to a
  `deleted/` folder rather than removing them.
- Mark deprecated code clearly ("DEPRECATED — do not extend") and keep it until its replacement is verified.

## Security

- Never hardcode passwords, API keys or other secrets — they come from `.env` (never committed). Don't log them.
- Validate all user input through forms or model validation, server-side, even when the browser checks it too.
  Validate uploads by file type and size.
- Keep Django's CSRF protection on. Never use `csrf_exempt`; `fetch()` posts send the CSRF token.
- Enforce permissions in the view (mixins / access checks) for every sensitive operation. Hiding a link or a
  button is not access control.
- Never expose administrative functions to unauthorised users: Django admin is superuser-only, and staff
  tools check the user's tier on every request.
- Escape user content in templates. Use `|safe` only on trusted content (e.g. sanitised rich-text fields),
  never on raw user input.
- Redirect targets from `?next=` must be validated as local URLs.
- Production runs `manage.py check --deploy` on every deploy, with `DEBUG` off.

## Media

- One media library model is the single source of truth for every image and video. Pages, items, banners and
  galleries reference it; none store their own files.
- Bulk-loading: files placed on the server (SFTP) are registered by an idempotent `import_*` management command
  that skips files already recorded and the `deleted/` folder. Uploads go to per-owner subfolders.
- Keep storage swappable (local disk now, S3-compatible later) — settings-only change, no model changes.

## Email

- Always send with Django's `send_mail()` / `EmailMessage`, never SMTP-specific code, so the backend is a
  settings-only swap (SMTP today, a provider such as Brevo via django-anymail later).
- Development hardcodes the console backend; production hardcodes SMTP. Never set `EMAIL_BACKEND` in `.env`.
- Production's `DEFAULT_FROM_EMAIL` must match the authenticated SMTP user.
- Mailing lists use double opt-in (confirm link only, no "reject" link) and a separate unsubscribe token.

## Staff tools and permissions

- Day-to-day operations happen in a purpose-built, mobile-first staff portal (`/staff/`), not Django admin.
  Django admin is for superusers and infrequent configuration.
- Access tiers via a Django group (e.g. `Staff Manager`), never per-user permissions. Read-only staff see the
  same pages without edit controls; every POST from them returns 403. Hide nav items a tier can't use.
- Every portal page has short, task-based help, and a test fails if a page has no help entry.
- Never delegate site-wide configuration, users/auth, layout components or credentials below superuser.

## CSV import / export

- Upload → preview → confirm. Nothing is saved until confirmed; confirm re-validates from the stored upload.
- One file per kind, imported in dependency order; export writes the same columns so an export re-imports with
  no changes. Rows match existing records on a stable key (slug, or a natural key).
- One transaction per import: any row error refuses the whole file. Imports never delete.
- Blank cell = keep the existing value; `-` = clear it. Booleans accept yes/no, true/false, 1/0, y/n. Choice
  columns accept the code or the label. Unknown columns and unmatched lookups are errors, never silent creates.
- Dates are `m/d/yyyy` (what Excel shows); also accept ISO. Never accept `d/m/yyyy`. Times accept 24-hour and
  12-hour. Write UTF-8 with BOM for Excel; read UTF-8 or Windows-1252.
- Provide management commands (`export_<x>`, `import_<x> --apply`, dry run by default) as well as portal pages.

## Migrations

- One model change per migration step; each step committed separately so it can be reverted on its own.
- Add new fields as nullable or with safe defaults first; migrate data; switch code over; remove old fields
  last, only after verifying. Write a dry-run-capable management command for data moves.
- Review every generated migration before running it; flag anything that drops columns or tables.
- Never edit an applied migration.

## Testing and code quality

- Write tests for new functionality in `apps/<app>/tests/test_<area>.py`. Cover permissions (each tier,
  including 403s), validation failures, and the main paths.
- After a change, run the relevant tests (`python manage.py test apps.<app>`), and the full suite before
  committing. Run `ruff check` and `ruff format`.
- Check for migration problems: `makemigrations --check --dry-run` must report nothing.
- Don't claim a feature works until its tests pass. Say plainly what wasn't tested (e.g. browser-side
  JavaScript without a real browser).

## Git, release and deploy

- `main` is what's deployed. All work happens on `dev` (or a feature branch merged into `dev`). `main` only ever
  fast-forwards to `dev` — never commit directly to `main` and never rewrite its history.
- Commit logical chunks separately with descriptive messages. Never commit secrets, `.env`, `STATIC_ROOT`,
  `media/` or `node_modules/`.
- **Code flows up, data flows down:** code goes dev → git → server; once the site is live, data is copied from
  the server down to dev, never the other way.
- **Never edit files on the server.** Every change goes through git and the deploy script.
- `scripts/release.sh` (run locally): checks you're on an up-to-date `dev`, `main` fast-forwards, no missing
  migrations, Tailwind output committed and current, tests pass; asks for confirmation; pushes `dev` → `main`;
  `--deploy` then runs the server deploy over SSH.
- `scripts/deploy.sh` (run on the server): lock against concurrent runs → refuse if the checkout is dirty or not
  a fast-forward → pull → `pip install` only if requirements changed → `check --deploy` → `migrate` →
  `createcachetable` → `collectstatic` → restart the service → health check against Gunicorn directly. Log
  every deploy; on failure print exact rollback commands (rollback stays manual because of migrations).
- On the server, run management commands as the app user with the venv's python:
  `sudo -u www-data /var/www/<project>/.venv/bin/python manage.py <command>`.
- The media directory must be owned by `www-data`.

## Important

- Do not modify production settings.
- Do not commit secrets or passwords.
- Ask before adding new dependencies.
- Ask before committing, and before deleting data, records or files.
- Never commit directly to `main`.
