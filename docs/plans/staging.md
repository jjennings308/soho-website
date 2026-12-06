# Staging site

Status: **on hold** until production moves to https://sohopittsburgh.com (decided by James 2026-12-06). Questions
marked **Ask James** are answered before the step that needs them. Nothing built yet.

Closes the "No staging site" known gap (AGENTS.md: a staging site with basic auth and mail to the console deploys any
branch through the same deploy script; staging gets disguised copies of production data only). Modelled on
ShareBucketList's staging, which runs on this server.

## The approach: today's site becomes staging

Today's site at soho.tazcomputer.com is the production preview. Production moves to sohopittsburgh.com **on the same
VPS**, and the soho.tazcomputer.com install then becomes staging. Staging isn't built as a second copy now: it comes
out of the move, so there is one new install (the real production) rather than two.

| | Today | After the move: production | After the move: staging |
|---|---|---|---|
| Address | soho.tazcomputer.com (preview) | sohopittsburgh.com (and www) | soho.tazcomputer.com |
| Code | `/var/www/soho`, `main` | a new install, `main` (**Ask James**: path) | `/var/www/soho`, any branch |
| Service | `soho.service`, 127.0.0.1:8000 | a new service (**Ask James**: name, port) | `soho.service` or renamed |
| Database | `soho_db` | a new database, loaded from today's | `soho_db`, then a nightly disguised copy of production |
| Settings | `config.settings.prod` | `config.settings.prod` | `config.settings.staging` |
| Mail | SMTP | SMTP | console only, whatever `.env` says |
| Access | nginx basic auth | public | nginx basic auth (kept), `noindex` on every page |
| Backups | none off the server yet | nightly to popsicletoes.us (`backup_prod.sh` pointed at it) | none needed (a copy) |

Which way round the move goes is the main open question (**Ask James**): either a fresh install for production with
today's data copied in, and today's install renamed to staging (below), or the other way round (today's install
becomes production under the new name, and staging is the fresh one). The steps below assume the first; the second
swaps which install is new and keeps the code steps the same.

## Steps

### 1. Code (one branch, built and tested here, before the move)

- `config/settings/staging.py`: production settings plus `STAGING = True`, `EMAIL_BACKEND` console, a "Staging"
  ribbon on every page (context processor + base template), an `X-Robots-Tag: noindex` middleware, a shorter HSTS,
  and its own in-memory `alerts` cache (one worker; SBL learnt that `/tmp` caches can end up owned by another user).
- `deploy.sh` takes the app directory, service, health-check address and host name, and the branch, as settings, so
  one script deploys both (`scripts/deploy_staging.sh [branch]` is a short wrapper). Production's behaviour stays as
  it is; its defaults move to the new production install.
- `scripts/backup_prod.sh` and `scripts/release.sh` default to the new production install.
- `scripts/staging_disguise.sql`, run right after each copy into staging, safe to run twice:
  - staff accounts (`auth_user`): email `user<id>@staging.invalid`, first and last names blanked (passwords kept, so
    staff sign in as usual);
  - members (`SoHoMember`): email `member<id>@staging.invalid`, names blanked, new confirmation and unsubscribe tokens;
  - event inquiries: name `Guest <id>`, email `inquiry<id>@staging.invalid`, phone blanked, message replaced;
  - newsletters: nothing queued to send.
- `scripts/sync_staging_from_prod.sh` (on the server, as james): lock → dump production (checked, as the backup does)
  → restore into staging's database → disguise → migrate (staging's branch may be ahead) → copy new media (add-only)
  → one log line; failures email ADMINS through production's `notify_admins` (staging's own mail goes nowhere).
- Tests: the staging settings send no mail and set `noindex`; the disguise SQL leaves no real email or phone in a
  restored test database.
- `deploy/production/README.md`: the move, step by step (below), with the exact commands.

### 2. The move (James, needs sudo; a quiet hour)

1. DNS for sohopittsburgh.com and www pointing at the VPS (**Ask James**: who manages that domain's DNS, and whether
   it currently points at another site that must keep working until the switch).
2. The new production install: `git clone`, `.venv`, `.env` (new `SECRET_KEY`; `ALLOWED_HOSTS` with the new names;
   the SMTP settings), its systemd unit, its nginx server block (public, no basic auth) and a TLS certificate
   (certbot).
3. Copy the data: a `pg_dump` of today's database restored into production's, and `media/` copied across. Staff
   accounts, members and content come with it.
4. Check the new site, then point backups, deploys and `/etc/soho/healthcheck.netrc` (or a production one without
   auth) at it. Update `AGENTS.project.md` (server facts).
5. Today's install becomes staging: switch its settings to `config.settings.staging`, keep its basic auth, and run
   the first `sync_staging_from_prod.sh` so it holds a disguised copy instead of real data. Add the nightly sync to
   cron (after the 02:50 backup), if wanted.
6. Close the "No staging site" gap.

## Open questions

- **Ask James:** which way round: a fresh install for production (as above), or today's install renamed to
  production and a fresh one for staging.
- **Ask James:** the new production install's path and service name (e.g. `/var/www/sohopittsburgh`,
  `sohopittsburgh.service`), and its Gunicorn port.
- **Ask James:** who manages sohopittsburgh.com's DNS, and what it points at today.
- **Ask James:** staging's data copy nightly, or only on demand before testing a branch.
- **Ask James:** when the move is planned, so the code in step 1 is ready before it.
