#!/usr/bin/env bash
# Back up SoHo production onto this machine (production is only read). Plan S7; ported from ShareBucketList.
#
#   bash scripts/backup_prod.sh            # run now
#   bash scripts/backup_prod.sh --check    # check the prerequisites; changes nothing
#   systemctl --user start soho-backup     # same as a run, via the daily timer's service
#
# Runs on the backup machine (popsicletoes.us), not on production and not in the repo's virtualenv: it needs ssh (a
# key for $PROD_HOST), rsync, flock and a pg_restore at least as new as production's Postgres. It needs this file and
# lib/soho_common.sh beside it: a clone of the repo, or the two copied.
#
# Layout under $SOHO_BACKUP_ROOT (default ~/backups/soho):
#   db/YYYY-MM-DD.dump       pg_dump -Fc, checked with pg_restore --list
#   files/YYYY-MM-DD/media/  rsync snapshots of media/; unchanged files are hard links to the previous day's
#                            (--link-dest), so each day is complete
#   backup.log               one line per run
# Retention: 14 daily, 8 weekly, 12 monthly (soho_keep), for dumps and snapshots alike.
# A failed run exits 1 (the unit shows failed in the journal), prunes nothing and emails ADMINS (fail()).
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# The clone this runs from: a failure is emailed to ADMINS through its manage.py when it has a .venv, else with
# sendmail and ADMIN_EMAIL / EMAIL_HOST_USER from its .env (soho_notify).
APP="${SOHO_APP:-$(cd "$HERE/.." && pwd)}"
PROD_HOST="${SOHO_PROD_HOST:-james@209.46.125.163}"
PROD_APP="${SOHO_PROD_APP:-/var/www/soho}"
ROOT="${SOHO_BACKUP_ROOT:-$HOME/backups/soho}"
KEEP_DAILY=14 KEEP_WEEKLY=8 KEEP_MONTHLY=12
MIN_TABLES=20  # a real dump has data in about 45 tables
LOG="$ROOT/backup.log"
DAY="$(date +%F)"
# log, fail, soho_ssh, soho_dump_prod, soho_dump_tables, soho_keep, soho_notify
. "$HERE/lib/soho_common.sh"

if [ "${1:-}" = "--check" ]; then
  ok=1
  say() { printf '%-28s %s\n' "$1" "$2"; }
  for tool in ssh rsync flock pg_restore; do
    if command -v "$tool" >/dev/null; then say "$tool" "found"; else say "$tool" "MISSING"; ok=0; fi
  done
  if soho_ssh true 2>/dev/null; then say "ssh $PROD_HOST" "ok"
  else say "ssh $PROD_HOST" "FAILED — add this machine's key to production's ~/.ssh/authorized_keys"; ok=0; fi
  if [ "$ok" = 1 ]; then
    remote=$(soho_ssh "pg_dump --version" 2>/dev/null | grep -oE '[0-9]+' | head -1)
    here=$(pg_restore --version | grep -oE '[0-9]+' | head -1)
    if [ -n "$remote" ] && [ "${here:-0}" -ge "$remote" ]; then say "pg_restore version" "$here (production's pg_dump: $remote; ok)"
    else say "pg_restore version" "$here — production's pg_dump is ${remote:-unknown}; install postgresql-client-${remote:-N}"; ok=0; fi
    if soho_ssh "test -r $PROD_APP/.env && test -r $PROD_APP/media" 2>/dev/null; then say "production files readable" "ok"
    else say "production files readable" "FAILED ($PROD_APP/.env or media/)"; ok=0; fi
  fi
  say "backups go to" "$ROOT ($(df -h "$(dirname "$ROOT")" 2>/dev/null | awk 'NR==2 {print $4 " free"}'))"
  case "$(soho_notify_how)" in
    manage.py) say "failures are emailed" "to ADMINS via $APP/manage.py notify_admins" ;;
    sendmail) say "failures are emailed" "to ADMINS via sendmail ($APP/.env)" ;;
    *) say "failures are emailed" "NOT — set ADMIN_EMAIL (and EMAIL_HOST_USER) in $APP/.env and install sendmail" ;;
  esac
  [ "$ok" = 1 ] && { echo "Ready."; exit 0; } || { echo "Not ready; fix the lines above."; exit 1; }
fi

mkdir -p "$ROOT/db" "$ROOT/files"
chmod 700 "$ROOT"
exec 9>"$ROOT/.backup.lock"
flock -n 9 || { log "skipped: another backup is running"; exit 0; }

# 1. Database: dump to a partial file, check it, then put it in place.
PART="$ROOT/db/.$DAY.dump.partial"
( umask 077; soho_dump_prod > "$PART" 2>>"$LOG" ) || { rm -f "$PART"; fail "could not dump production (SSH to $PROD_HOST or pg_dump)"; }
TABLES=$(soho_dump_tables "$PART")
[ "${TABLES:-0}" -gt "$MIN_TABLES" ] || { rm -f "$PART"; fail "production dump looks wrong ($TABLES tables with data); kept the earlier backups"; }
mv -f "$PART" "$ROOT/db/$DAY.dump"

# 2. Files: a new dated snapshot of media/, hard-linking what the latest earlier one already has.
PREV=$(find "$ROOT/files" -mindepth 1 -maxdepth 1 -type d -name '????-??-??' \
  ! -name "$DAY" -printf '%f\n' 2>/dev/null | sort | tail -1)
SNAP="$ROOT/files/.$DAY.partial"
rm -rf "$SNAP"
mkdir -p "$SNAP/media"
link=()
[ -n "$PREV" ] && link=(--link-dest="$ROOT/files/$PREV/media")
rsync -a --delete "${link[@]}" -e "ssh -o BatchMode=yes -o ConnectTimeout=20" \
  "$PROD_HOST:$PROD_APP/media/" "$SNAP/media/" 2>>"$LOG" \
  || { rm -rf "$SNAP"; fail "could not copy media/ (database backup $DAY.dump is kept)"; }
rm -rf "$ROOT/files/$DAY"
mv "$SNAP" "$ROOT/files/$DAY"

# 3. Retention, only after a good run, so the newest backups are never the ones pruned.
prune() {  # prune <dir> <suffix>: delete dated entries soho_keep doesn't keep
  local dir="$1" suffix="$2" name
  local -A keep=()
  while read -r name; do keep[$name]=1; done < <(
    find "$dir" -mindepth 1 -maxdepth 1 -name "????-??-??$suffix" -printf '%f\n' | sed "s/$suffix\$//" \
      | soho_keep "$KEEP_DAILY" "$KEEP_WEEKLY" "$KEEP_MONTHLY")
  find "$dir" -mindepth 1 -maxdepth 1 -name "????-??-??$suffix" -printf '%f\n' | while read -r name; do
    [ -n "${keep[${name%"$suffix"}]:-}" ] || rm -rf "${dir:?}/$name"
  done
}
prune "$ROOT/db" ".dump"
prune "$ROOT/files" ""

SIZE=$(du -sh "$ROOT/db/$DAY.dump" | cut -f1)
COUNT=$(find "$ROOT/db" -name '????-??-??.dump' | wc -l)
FILES=$(find "$ROOT/files/$DAY" -type f | wc -l)
log "ok: $DAY.dump ($SIZE, $TABLES tables), files/$DAY ($FILES files); $COUNT dumps kept"
