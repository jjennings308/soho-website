#!/usr/bin/env bash
# Restore drill: prove a backup dump restores and is usable. Run it monthly (plan S7; ported from ShareBucketList).
#
#   bash scripts/restore_check.sh ~/db_backups/drill.dump
#
# Needs Docker and this repo with its .venv (so: the dev machine; copy a dump over from the backup machine with scp
# first, see scripts/README.md). It starts a throwaway Postgres container on a random local port, restores the dump
# into it, checks the migrations against this code and prints a row count for every model in SoHo's apps, then
# removes the container. The dev database and production are never touched: Django is pointed at the container
# through DB_* in the environment, which win over .env.
#   SOHO_DRILL_PG   the Postgres image (default postgres:17; use production's major version or newer)
set -uo pipefail

DUMP="${1:-}"
[ -n "$DUMP" ] && [ -r "$DUMP" ] || { echo "usage: $0 <dump file>" >&2; exit 2; }
APP="$(cd "$(dirname "$0")/.." && pwd)"
PY="$APP/.venv/bin/python"
IMAGE="${SOHO_DRILL_PG:-postgres:17}"
NAME="soho-restore-check-$$"
PASS="$(head -c 18 /dev/urandom | base64 | tr -d '/+=')"

cleanup() { docker rm -f "$NAME" >/dev/null 2>&1; }
trap cleanup EXIT
step() { printf '\n== %s\n' "$*"; }
die() { echo "RESTORE CHECK FAILED: $*" >&2; exit 1; }

step "Dump: $DUMP ($(du -h "$DUMP" | cut -f1), $(pg_restore -l "$DUMP" 2>/dev/null | grep -c 'TABLE DATA') tables with data)"
pg_restore -l "$DUMP" >/dev/null 2>&1 || die "pg_restore cannot read it"

step "Starting a throwaway $IMAGE"
docker run -d --rm --name "$NAME" -e POSTGRES_USER=check -e POSTGRES_PASSWORD="$PASS" -e POSTGRES_DB=check \
  -p 127.0.0.1::5432 "$IMAGE" >/dev/null || die "could not start the container"
for _ in $(seq 60); do docker exec "$NAME" pg_isready -U check -d check -q 2>/dev/null && break; sleep 1; done
docker exec "$NAME" pg_isready -U check -d check -q || die "Postgres did not start"
PORT="$(docker port "$NAME" 5432/tcp | head -1 | sed 's/.*://')"
export DB_HOST=127.0.0.1 DB_PORT="$PORT" DB_NAME=check DB_USER=check DB_PASSWORD="$PASS"

step "Restoring"
ERRORS=$(PGPASSWORD="$PASS" pg_restore -h 127.0.0.1 -p "$PORT" -U check -d check --no-owner --no-privileges "$DUMP" 2>&1)
[ -z "$ERRORS" ] || { printf '%s\n' "$ERRORS" | tail -20; die "pg_restore reported errors"; }
echo "restored"

cd "$APP" || exit 1
# Dev settings (manage.py defaults to production); DB_* above point them at the container.
export DJANGO_SETTINGS_MODULE=config.settings.dev
step "Migrations (this code vs the backup)"
if "$PY" manage.py migrate --check >/dev/null 2>&1; then
  echo "all of this code's migrations are in the backup"
else
  echo "not yet in the backup (normal when this code is ahead of production):"
  "$PY" manage.py showmigrations --plan 2>/dev/null | grep '^\[ \]' || die "could not read migrations"
fi

step "Row counts"
"$PY" manage.py shell -c '
import sys
from django.apps import apps
for label in ("core", "content", "media", "menu", "events", "members", "social", "staff"):
    for model in apps.get_app_config(label).get_models():
        print(f"{label + "." + model.__name__:>40} {model._base_manager.count()}")
from apps.menu.models import MenuItem
sys.exit(0 if MenuItem._base_manager.exists() else 3)
' || die "Django could not read the restored database, or it has no menu items"
step "OK: the backup restores and Django can read it"
