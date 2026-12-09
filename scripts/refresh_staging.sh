#!/usr/bin/env bash
#
# Replace staging's database and media with copies of production's (cutover plan Phase 3, step 3). Production is
# only read.
#
# Run on the VPS as your normal (sudo-capable) login user, or from your laptop through scripts/stage.sh --refresh:
#     /var/www/soho/scripts/refresh_staging.sh          # asks before replacing anything
#     /var/www/soho/scripts/refresh_staging.sh --yes    # no question (stage.sh asks first)
#     ... --no-start   restore data and media only; leave staging stopped and unmigrated for deploy_staging.sh
#                      --force to migrate with the branch it deploys (what stage.sh --refresh does, so a branch's
#                      migrations never land on the old branch's schema)
#
# Steps: lock (and staging's deploy lock) → safety checks → pg_dump production → stop soho-staging → drop, create and
# restore staging's database → rsync media → migrate → start soho-staging → health check. One line per run in
# staging's logs/refresh.log; a failure emails ADMINS through production's manage.py notify_admins.
#
# Staging gets a plain copy, users and passwords included (AGENTS.project.md, Deviations, James 2026-12-08); sessions
# don't carry over because staging has its own SECRET_KEY. Static files come from the code: deploy_staging.sh
# collects them. If this fails after the database was dropped, staging stays down until the next refresh;
# production is never affected.

set -Eeuo pipefail

PROD_DIR=/var/www/soho
STAGING_DIR=/var/www/soho-staging
APP_USER=www-data
STAGING_SERVICE=soho-staging.service
STAGING_URL=http://127.0.0.1:8001
DUMP_DIR="$STAGING_DIR/backups/refresh"
LOG_FILE="$STAGING_DIR/logs/refresh.log"
LOCK_FILE=/tmp/soho-staging-refresh.lock
DEPLOY_LOCK_FILE=/tmp/soho-staging-deploy.lock  # deploy.sh's lock for /var/www/soho-staging

CURRENT_STEP="starting"

as_app() { sudo -u "$APP_USER" "$@"; }
step()   { CURRENT_STEP="$*"; printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()    { printf '\n\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

# env_of DIR NAME DEFAULT: NAME's value from DIR/.env (read as the app user; surrounding quotes dropped), else DEFAULT.
env_of() {
    local v
    v=$(as_app grep -m1 "^$2=" "$1/.env" 2>/dev/null | cut -d= -f2- \
        | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true)
    echo "${v:-$3}"
}

log_line() {
    printf '%s  %-8s  %s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" "${SUDO_USER:-$USER}" "$2" \
        | as_app tee -a "$LOG_FILE" >/dev/null 2>&1 || true
}

# On any failure: log it and email ADMINS (production's notify_admins, as the app user). No secrets in the body.
on_failure() {
    local status=$?
    trap - ERR
    log_line FAILED "$CURRENT_STEP"
    printf '\n\033[31m✗ Refresh failed during: %s\033[0m\n' "$CURRENT_STEP" >&2
    {
        echo "Staging refresh failed during: $CURRENT_STEP"
        echo
        echo "Host: $(hostname)  Run by: ${SUDO_USER:-$USER}  Log: $LOG_FILE"
        echo "If the database was already dropped, staging is down until the next refresh; production is unaffected."
    } | (cd "$PROD_DIR" && as_app env DJANGO_SETTINGS_MODULE=config.settings.prod "$PROD_DIR/.venv/bin/python" \
            manage.py notify_admins --subject "Staging refresh failed") >/dev/null 2>&1 \
        || echo "(could not email ADMINS)" >&2
    exit "$status"
}

main() {
    local assume_yes=false start=true
    for arg in "$@"; do
        case "$arg" in
            --yes) assume_yes=true ;;
            --no-start) start=false ;;
            *) die "Unknown option: $arg (usage: refresh_staging.sh [--yes] [--no-start])" ;;
        esac
    done

    # Commands below run as the app user, which can't enter your home folder; find (and others) fail when started in
    # a folder they can't return to. Every path here is absolute (2026-12-09: the first refresh stopped this way).
    cd /

    exec 8>"$LOCK_FILE"
    flock -n 8 || die "Another staging refresh is already running."
    exec 9>"$DEPLOY_LOCK_FILE"
    flock -n 9 || die "A staging deploy is running; try again when it has finished."

    step "Safety checks"
    [[ -d $STAGING_DIR ]] || die "No staging install at $STAGING_DIR."
    sudo test -r "$STAGING_DIR/.env" || die "No $STAGING_DIR/.env."
    sudo test -r "$PROD_DIR/.env" || die "No $PROD_DIR/.env."
    systemctl cat "$STAGING_SERVICE" >/dev/null 2>&1 || die "$STAGING_SERVICE isn't installed."

    local prod_db staging_db staging_user staging_host staging_port
    prod_db=$(env_of "$PROD_DIR" DB_NAME soho_db)
    staging_db=$(env_of "$STAGING_DIR" DB_NAME '')
    staging_user=$(env_of "$STAGING_DIR" DB_USER '')
    staging_host=$(env_of "$STAGING_DIR" DB_HOST localhost)
    staging_port=$(env_of "$STAGING_DIR" DB_PORT 5432)
    [[ -n $staging_db && -n $staging_user ]] || die "Set DB_NAME and DB_USER in $STAGING_DIR/.env."
    [[ $staging_db != "$prod_db" ]] || die "Staging's DB_NAME is production's ($prod_db). Refusing."
    [[ $staging_db =~ ^[A-Za-z0-9_]+$ && $staging_user =~ ^[A-Za-z0-9_]+$ ]] \
        || die "Unexpected characters in staging's DB_NAME or DB_USER."
    [[ $(env_of "$STAGING_DIR" SITE_URL '') != "$(env_of "$PROD_DIR" SITE_URL '')" ]] \
        || die "Staging's SITE_URL is production's. Refusing."
    echo "Production database: $prod_db  →  staging database: $staging_db (owner $staging_user)"
    as_app mkdir -p "$STAGING_DIR/logs"  # git-ignored, so a fresh clone has none; the settings log errors there

    if ! $assume_yes; then
        local answer=""
        read -r -p "This replaces staging's database and media with production's. Continue? [y/N] " answer || true
        [[ $answer == [yY] ]] || die "Aborted — nothing changed."
    fi

    trap on_failure ERR

    step "Dumping production"
    local dump
    dump="$DUMP_DIR/prod-$(date '+%Y%m%d-%H%M%S').dump"
    # As the app user, reading production's .env there, so the password never appears on a command line or here.
    as_app bash -s "$PROD_DIR" "$dump" <<'DUMP'
set -euo pipefail
cd "$1"
envval() { local v; v=$(grep -m1 "^$1=" .env | cut -d= -f2- | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true); echo "${v:-$2}"; }
umask 077
mkdir -p "$(dirname "$2")"
PGPASSWORD="$(envval DB_PASSWORD '')" pg_dump -Fc -f "$2.partial" -h "$(envval DB_HOST localhost)" \
    -p "$(envval DB_PORT 5432)" -U "$(envval DB_USER soho_user)" "$(envval DB_NAME soho_db)"
mv "$2.partial" "$2"
DUMP
    echo "Saved $dump ($(as_app du -h "$dump" | cut -f1))"

    step "Stopping $STAGING_SERVICE"
    sudo systemctl stop "$STAGING_SERVICE"

    step "Recreating $staging_db"
    sudo -u postgres dropdb --force --if-exists "$staging_db"
    sudo -u postgres createdb -O "$staging_user" "$staging_db"

    step "Restoring production's data into $staging_db"
    # Connect as the staging user (password from staging's .env), so everything restored belongs to it.
    as_app bash -s "$STAGING_DIR" "$dump" "$staging_host" "$staging_port" "$staging_user" "$staging_db" <<'RESTORE'
set -euo pipefail
cd "$1"
password=$(grep -m1 '^DB_PASSWORD=' .env | cut -d= -f2- | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true)
PGPASSWORD="$password" pg_restore --no-owner --no-acl --exit-on-error -h "$3" -p "$4" -U "$5" -d "$6" "$2"
RESTORE

    step "Copying media"
    sudo rsync -a --delete "$PROD_DIR/media/" "$STAGING_DIR/media/"
    echo "Staging media: $(sudo du -sh "$STAGING_DIR/media" | cut -f1)"

    if ! $start; then
        trap - ERR
        as_app find "$DUMP_DIR" -maxdepth 1 -name 'prod-*.dump' ! -path "$dump" -delete
        log_line OK "$(basename "$dump") (not started)"
        printf '\n\033[32m✓ Staging data refreshed from production\033[0m (%s). Staging is stopped until\n' \
            "$(basename "$dump")"
        echo "  deploy_staging.sh <branch> --force migrates and starts it."
        return 0
    fi

    step "Applying staging's migrations"
    (cd "$STAGING_DIR" && as_app env DJANGO_SETTINGS_MODULE=config.settings.staging \
        "$STAGING_DIR/.venv/bin/python" manage.py migrate --noinput)

    step "Starting $STAGING_SERVICE"
    sudo systemctl start "$STAGING_SERVICE"
    sleep 3
    systemctl is-active --quiet "$STAGING_SERVICE" \
        || { sudo systemctl status "$STAGING_SERVICE" --no-pager -n 20 || true; false; }

    step "Health check ($STAGING_URL)"
    local host code path
    host=$(env_of "$STAGING_DIR" SITE_URL '')
    host=${host#*://}
    host=${host%%/*}
    for path in /healthz/ /; do
        code=""
        for _ in 1 2 3 4 5; do
            code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 \
                -H "Host: $host" -H "X-Forwarded-Proto: https" "$STAGING_URL$path" || true)
            [[ $code =~ ^[23] ]] && break
            sleep 2
        done
        printf '  %-10s HTTP %s\n' "$path" "${code:-no response}"
        [[ $code =~ ^[23] ]]
    done

    trap - ERR
    # Keep only the newest dump: production's own backups are the history.
    as_app find "$DUMP_DIR" -maxdepth 1 -name 'prod-*.dump' ! -path "$dump" -delete
    log_line OK "$(basename "$dump")"
    printf '\n\033[32m✓ Staging refreshed from production\033[0m (%s)\n' "$(basename "$dump")"
}

main "$@"
