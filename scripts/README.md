# scripts/

| Script | Runs on | What it does |
|---|---|---|
| `release.sh` | dev machine | Checks your `main` matches GitHub, then runs `deploy.sh` on the VPS over SSH (needs `SOHO_SSH`). |
| `deploy.sh` | VPS | Deploys `origin/main` (steps in its header). Logs to `logs/deploy.log`. |
| `backup_prod.sh` | backup machine (popsicletoes.us) | Nightly copy of production's database and `media/`. |
| `restore_check.sh` | dev machine | Monthly restore drill: proves a backup restores and Django can read it. |
| `lib/soho_common.sh` | (sourced) | Shared helpers: logging, `fail`, `soho_notify`, SSH, dump, retention. |
| `check_layers.py` | dev machine, CI | Apps only depend down the layer table in `AGENTS.project.md` (`--models` checks foreign keys too). |

## Deploy (deploy.sh)

What it does on every deploy, in order: lock → refuse a dirty checkout → `git merge --ff-only` → `pip install` only
if `requirements/` changed → `check --deploy` → **when migrations are pending:** `pg_dump` to
`backups/pre-migrate/` (newest 10 kept), then `migrate` → `createcachetable` → `collectstatic` (no `--clear`) →
restart → **health check** → prune hashed static files older than a week (`manage.py prune_static`).

The health check asks Gunicorn directly (home page, `/healthz/`) and then nginx (home page, the stylesheet the home
page links, `/healthz/`), and exits 1 if any of them doesn't answer 2xx/3xx. On a failure after the code moved it
prints the exact rollback commands, and the pre-migration dump if it took one.

The host it checks is `SITE_URL`'s host from the app's `.env` (`soho.tazcomputer.com` if `.env` has none;
`SOHO_HEALTH_HOST` overrides it when running `deploy.sh` by hand). Changing `SITE_URL` at the cutover moves the check
to `sohopittsburgh.com` with nothing else to change. The check asks this server's nginx directly (`--resolve`), so it
doesn't depend on DNS.

**Set up once on the VPS (James, needs sudo):** while a site is behind basic auth, the check through nginx needs its
login, in a file only root can read. curl sends a login only to the host it names, so the file can stay after the
cutover (keep it: staging stays behind basic auth). Without it the check still runs, and a 401 means the login is
missing.

```bash
sudo install -d -m 700 /etc/soho
sudo install -m 600 /dev/null /etc/soho/healthcheck.netrc
sudo nano /etc/soho/healthcheck.netrc      # one line, with the real login:
#   machine soho.tazcomputer.com login USER password PASS
```

`pg_dump` runs as `www-data` with the database settings from `.env`, so nothing else is needed for the pre-migration
dump. `backups/` is git-ignored.

## Staging (stage.sh, deploy_staging.sh, refresh_staging.sh)

Staging is `soho.tazcomputer.com`: its own install in `/var/www/soho-staging`, database `soho_staging` and
`soho-staging.service` on `127.0.0.1:8001`, with `config.settings.staging` (mail redirected to one address, a STAGING
banner, `noindex`, no analytics) and nginx basic auth. Production is only ever read. Setup steps are in
`docs/plans/done/production-cutover.md`, Phase 3 Part B; the service and nginx files are in `deploy/`.

From the laptop (needs `SOHO_SSH`, like `release.sh`):

```bash
scripts/stage.sh my-branch              # put a pushed branch on staging (must match GitHub)
scripts/stage.sh my-branch --refresh    # fresh copy of production's data and media first
scripts/stage.sh main                   # back to main
```

- **`stage.sh`** checks the branch is on GitHub and matches your local copy, asks, then runs the two scripts below on
  the VPS over SSH.
- **`deploy_staging.sh [branch] [--force]`** (VPS) runs production's `deploy.sh` with staging's settings
  (`SOHO_APP_DIR`, `SOHO_SERVICE`, `SOHO_HEALTH_URL`, `SOHO_BRANCH`, `SOHO_ANY_BRANCH=1`): the same steps as a
  production deploy, but it may switch to any branch. Its log is `/var/www/soho-staging/logs/deploy.log`.
- **`refresh_staging.sh [--yes] [--no-start]`** (VPS) replaces staging's database and media with production's: dump,
  drop and restore `soho_staging`, `rsync` media, migrate, start, health check. It refuses if staging's `.env` names
  production's database or `SITE_URL`. One line per run in `/var/www/soho-staging/logs/refresh.log`; a failure
  emails ADMINS. `--no-start` (what `stage.sh --refresh` uses) stops after the media so the deploy migrates with the
  branch's own code.

Use `--refresh` when moving staging off a branch that added migrations, or to see production's latest content.
Staging's copy includes users and passwords (AGENTS.project.md, Deviations); sessions don't carry over.

## Error emails and job reports

- **Server errors** email `ADMIN_EMAIL` (from `.env`) through `apps.core.alerts.AlertEmailHandler`: the error, the
  path, the user id and the traceback, never POST data, the query string, cookies, headers or local variables; one
  email per distinct error per hour (the next one says how many repeats there were). Everything still goes to
  `logs/django_errors.log`.
- **Scripts and scheduled jobs** report to the same address, never a crontab `MAILTO` or another address setting:
  `apps.core.job_mail.report(subject, body)` from Python, `manage.py notify_admins --subject …` (body on stdin) from
  shell, which `fail()` in `lib/soho_common.sh` uses. Subjects start `[SoHo job]`. No secrets or personal data in
  bodies.
- Both send from `SERVER_EMAIL`, which production sets to the SMTP sender (`EMAIL_HOST_USER`).
- **Test the mail** on the VPS:
  `echo hello | sudo -u www-data DJANGO_SETTINGS_MODULE=config.settings.prod /var/www/soho/.venv/bin/python manage.py notify_admins --subject test`

Scheduled jobs: the purge of unconfirmed mailing-list sign-ups (2026-12-11), a systemd timer on the VPS
(`deploy/systemd/soho-purge-unconfirmed.*`) running `manage.py purge_unconfirmed_members --apply` daily; the command
reports a failure to `ADMINS` itself. A new job runs its command and pipes any failure to `notify_admins`.

## Production backups (backup_prod.sh, on popsicletoes.us)

Every night it copies production onto the backup machine, only ever reading production:

- `~/backups/soho/db/YYYY-MM-DD.dump`: the database (`pg_dump -Fc`), checked before it is kept;
- `~/backups/soho/files/YYYY-MM-DD/media/`: `media/`. Files that didn't change share disk space with the day before
  (hard links), so every day is a full copy.

It keeps 14 daily, 8 weekly and 12 monthly backups, and writes one line per run to `~/backups/soho/backup.log`. A
failed run exits 1, deletes nothing, emails `ADMIN_EMAIL` and shows as failed in `systemctl --user status
soho-backup`. It runs at 02:50, after ShareBucketList's backup.

**Set up once on popsicletoes.us** (the SSH key and `rsync` are already there for ShareBucketList's backup):

```bash
git clone git@github.com:jjennings308/soho-website.git ~/projects/soho-website
printf 'ADMIN_EMAIL=you@example.com\nEMAIL_HOST_USER=sender@example.com\n' > ~/projects/soho-website/.env   # for failure emails (sendmail)
bash ~/projects/soho-website/scripts/backup_prod.sh --check     # every line should say ok; changes nothing
bash ~/projects/soho-website/scripts/backup_prod.sh             # the first backup, now
cp ~/projects/soho-website/deploy/backup/soho-backup.* ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now soho-backup.timer
```

The clone only provides the scripts; it needs no virtualenv. Run `git pull` there when the scripts change.
`--check` also compares `pg_restore` with production's `pg_dump` version, and says how failures will be emailed.

**Checking on it:** `tail ~/backups/soho/backup.log`, `systemctl --user list-timers soho-backup.timer`,
`journalctl --user -u soho-backup`.

## Restore drill (restore_check.sh, monthly, on the dev machine)

It proves a backup can be restored. It needs Docker and the repo's `.venv`:

```bash
scp popsicletoes.us:backups/soho/db/$(date +%F).dump ~/db_backups/soho-drill.dump
bash scripts/restore_check.sh ~/db_backups/soho-drill.dump && rm ~/db_backups/soho-drill.dump
```

It restores the dump into a throwaway Postgres container (`postgres:17`; set `SOHO_DRILL_PG` to match production's
major version or newer), lists any of this code's migrations that aren't in the backup yet (normal when the code is
ahead of production), prints a row count for every model and removes the container. It fails if there are no menu
items. Neither the dev database nor production is touched. It ends with `OK` or `RESTORE CHECK FAILED: …`.

**Restoring production for real** is James's call, after a `pg_dump` of whatever is there now. Restore the dump with
`pg_restore --clean --if-exists --no-owner -d <DB_NAME>`, copy the day's `files/…/media/` back with `rsync`, then
restart the app.
