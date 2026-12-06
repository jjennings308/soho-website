# shellcheck shell=bash
# Shared helpers for the scripts that read production (backup_prod.sh). Ported from ShareBucketList's
# scripts/lib/sbl_common.sh (plan S7, 2026-12-06).
# Source it; it defines functions only, and runs nothing.
#
# The caller sets LOG (a file) before calling log/fail, PROD_HOST and PROD_APP before soho_ssh/soho_dump_prod, and
# APP (this clone) for soho_notify.

# One timestamped line to stdout and $LOG.
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" | tee -a "$LOG"; }
# Log the failure, email it to ADMINS with the log's last 30 lines (soho_notify), and exit 1.
fail() {
  log "FAILED: $*"
  { echo "FAILED: $*"; echo; echo "Host: $(hostname)  Log: $LOG"; echo "Last 30 lines:"; tail -n 30 "$LOG" 2>/dev/null; } \
    | soho_notify "$(basename "$0") failed"
  exit 1
}

# Read one value from an .env file without sourcing it (values can contain spaces).
#   envval NAME [file]   (default: $APP/.env)
envval() { grep -m1 "^$1=" "${2:-$APP/.env}" 2>/dev/null | cut -d= -f2- | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/'; }

# Email stdin to ADMINS (AGENTS.md, Email): scripts tell James through ADMIN_EMAIL, never another address setting or
# a crontab MAILTO. Bodies hold counts, steps, paths and log tails: no secrets or personal data.
#   soho_notify SUBJECT < body
# Through `manage.py notify_admins` when this clone has a .venv (its .env and mail settings are used); otherwise
# (the backup machine) ADMIN_EMAIL and EMAIL_HOST_USER from this clone's .env and `sendmail -t`. If neither works,
# one log line and carry on: a script never fails because of its own report.
soho_notify_how() {  # prints "manage.py", "sendmail" or "none"
  if [ -n "${APP:-}" ] && [ -f "$APP/manage.py" ] && [ -x "$APP/.venv/bin/python" ]; then echo manage.py; return; fi
  if [ -n "${APP:-}" ] && [ -n "$(envval ADMIN_EMAIL)" ] && command -v sendmail >/dev/null 2>&1; then
    echo sendmail; return
  fi
  echo none
}
soho_notify() {
  local subject="$1" body how
  body="$(cat)"
  how="$(soho_notify_how)"
  if [ "$how" = manage.py ]; then
    printf '%s\n' "$body" | ( cd "$APP" && DJANGO_SETTINGS_MODULE="${SOHO_NOTIFY_SETTINGS:-config.settings.dev}" \
      "$APP/.venv/bin/python" manage.py notify_admins --subject "$subject" ) >/dev/null 2>&1 && return 0
  elif [ "$how" = sendmail ]; then
    local to from
    to="$(envval ADMIN_EMAIL)"
    from="$(envval EMAIL_HOST_USER)"
    printf 'To: %s\n%sSubject: [SoHo job] %s\n\n%s\n' "$to" "${from:+From: $from
}" "$subject" "$body" | sendmail -t && return 0
  fi
  if [ -n "${LOG:-}" ]; then log "could not email ADMINS ($subject)"; else echo "could not email ADMINS ($subject)" >&2; fi
  return 0
}

# ssh to production, never prompting.
soho_ssh() { ssh -o BatchMode=yes -o ConnectTimeout=20 "$PROD_HOST" "$@"; }

# Write a custom-format pg_dump of production to stdout. The remote commands go over stdin as a quoted heredoc, so
# nothing is expanded here; the password is read from the server's .env there and never printed or passed on a
# command line. The defaults match config/settings/prod.py.
soho_dump_prod() {
  soho_ssh bash -s "$PROD_APP" <<'REMOTE'
set -euo pipefail
cd "$1"
envval() { local v; v=$(grep -m1 "^$1=" .env | cut -d= -f2- | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true); echo "${v:-$2}"; }
PGPASSWORD="$(envval DB_PASSWORD '')" pg_dump -Fc -h "$(envval DB_HOST localhost)" -p "$(envval DB_PORT 5432)" \
  -U "$(envval DB_USER soho_user)" "$(envval DB_NAME soho_db)"
REMOTE
}

# How many tables have data in a dump.
soho_dump_tables() { pg_restore -l "$1" 2>/dev/null | grep -c "TABLE DATA"; }

# Retention: read dated names (YYYY-MM-DD, one per line, any order) on stdin and print the ones to keep: the newest
# $1 (daily), the newest in each of the $2 most recent ISO weeks (weekly) and the newest in each of the $3 most
# recent months (monthly). Pure: no files are touched, so it can be tested on its own.
soho_keep() {
  local daily="$1" weekly="$2" monthly="$3"
  local -a dates
  mapfile -t dates < <(grep -E '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' | sort -r -u)
  local -A keep=() seen_week=() seen_month=()
  local d week month weeks=0 months=0 i=0
  for d in "${dates[@]}"; do
    if (( i < daily )); then keep[$d]=1; fi
    i=$((i + 1))
    week=$(date -d "$d" +%G-%V)
    if [[ -z "${seen_week[$week]:-}" ]]; then
      seen_week[$week]=1
      if (( weeks < weekly )); then keep[$d]=1; fi
      weeks=$((weeks + 1))
    fi
    month=${d:0:7}
    if [[ -z "${seen_month[$month]:-}" ]]; then
      seen_month[$month]=1
      if (( months < monthly )); then keep[$d]=1; fi
      months=$((months + 1))
    fi
  done
  for d in "${dates[@]}"; do [[ -n "${keep[$d]:-}" ]] && echo "$d"; done
  return 0
}
