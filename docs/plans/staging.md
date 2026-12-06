# Staging site

Status: planned (S8, 2026-12-06); questions marked **Ask James** to answer before the step that needs them. Nothing
built yet.

A second copy of SoHo on the same VPS, deployed from any branch by the same `deploy.sh`, so a branch can be clicked
through on real (disguised) data before it reaches production. Closes the "No staging site" known gap (AGENTS.md: a
staging site with basic auth and mail to the console deploys any branch through the same deploy script; staging
gets disguised copies of production data only). Modelled on ShareBucketList's staging, which runs on this server.

## What it is

| | Production | Staging |
|---|---|---|
| Address | soho.tazcomputer.com | staging.soho.tazcomputer.com (**Ask James**) |
| Code | `/var/www/soho`, `main` | `/var/www/soho_staging`, any branch |
| Service | `soho.service`, Gunicorn on 127.0.0.1:8000 | `soho_staging.service`, Gunicorn on 127.0.0.1:8010, 1 worker |
| Database | `soho_db` | `soho_staging` (own role) |
| Settings | `config.settings.prod` | `config.settings.staging` |
| Mail | SMTP | console only, whatever `.env` says |
| Data | real | nightly disguised copy of production |
| Media | `media/` | its own `media/`, add-only copy of production's |
| Access | nginx basic auth (preview) | nginx basic auth, and `noindex` on every page |

## Steps

### 1. Code (one branch, built and tested here)

- `config/settings/staging.py`: production settings plus `STAGING = True`, `EMAIL_BACKEND` console, a "Staging" ribbon
  on every page (context processor + base template), an `X-Robots-Tag: noindex` middleware, a shorter HSTS, and its
  own in-memory `alerts` cache (one worker; SBL learnt that `/tmp` caches can end up owned by another user).
- `deploy.sh` takes the app directory, service, health-check port and branch as settings, so one script deploys both
  (`scripts/deploy_staging.sh [branch]` is a short wrapper). Production's behaviour stays exactly as it is.
- `scripts/staging_disguise.sql`, run right after each restore, safe to run twice:
  - staff accounts (`auth_user`): email `user<id>@staging.invalid`, first and last names blanked (passwords kept, so
    staff sign in as usual);
  - members (`SoHoMember`): email `member<id>@staging.invalid`, names blanked, new confirmation and unsubscribe tokens;
  - event inquiries: name `Guest <id>`, email `inquiry<id>@staging.invalid`, phone blanked, message replaced;
  - newsletters: nothing queued to send.
- `scripts/sync_staging_from_prod.sh` (on the server, as james): lock → dump production (checked, as the backup does)
  → restore into `soho_staging` → disguise → migrate (staging's branch may be ahead) → copy new media (add-only) → one
  log line; failures email ADMINS through production's `notify_admins` (staging's own mail goes nowhere).
- Tests: the staging settings send no mail and set `noindex`; the disguise SQL leaves no real email or phone in a
  restored test database.

### 2. Server set-up (James, needs sudo; steps written into `deploy/staging/README.md` in step 1)

- DNS record for the staging name (**Ask James**: who manages tazcomputer.com DNS).
- Postgres role and database `soho_staging`.
- `git clone` to `/var/www/soho_staging`, its own `.venv` and `.env` (new `SECRET_KEY`; database settings; no SMTP
  password needed).
- `soho_staging.service` (systemd unit file in `deploy/staging/`), nginx server block with basic auth (**Ask James**:
  same login as the production preview, or a separate one) and a TLS certificate (certbot).
- Cron for the nightly sync (after the 02:50 backup), and the first sync by hand.

### 3. First use

- Deploy a branch with `deploy_staging.sh <branch>`, click through it, compare with production.
- Record in `AGENTS.project.md` (project facts) and close the gap.

## Open questions

- **Ask James:** the staging host name, and who manages its DNS.
- **Ask James:** the basic-auth login for staging: the production preview's, or its own.
- **Ask James:** nightly sync, or only on demand (`sync_staging_from_prod.sh` by hand before testing a branch).
- **Ask James:** when the public site launches and production's basic auth comes off, staging keeps its own.
