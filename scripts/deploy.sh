#!/usr/bin/env bash
#
# Deploy the latest `main` on the production VPS, or (with the SOHO_* settings
# below, as scripts/deploy_staging.sh sets them) any branch on staging.
#
# Run on the VPS as your normal (sudo-capable) login user:
#     /var/www/soho/scripts/deploy.sh            # deploy if origin/main has new commits
#     /var/www/soho/scripts/deploy.sh --force    # re-run every step even if up to date
#
# Steps: lock → refuse a dirty checkout → pull (fast-forward only; staging may
# switch to any branch) → pip install
# if requirements changed → Django deploy checks → pg_dump + migrate when
# migrations are pending → createcachetable → collectstatic → restart
# soho.service → health check (Gunicorn directly, then through nginx) → prune
# hashed static files older than a week. Every deploy is logged to
# logs/deploy.log.
#
# Rollback is deliberately manual (the failure message prints the exact
# commands), because migrations that already ran may need reversing by hand.
# The pre-migration dumps are in backups/pre-migrate/ (newest 10 kept).
#
# Environment overrides (production needs none; the defaults are production's):
#     SOHO_APP_DIR       The install to deploy (default /var/www/soho).
#     SOHO_SERVICE       Its systemd service (default soho.service).
#     SOHO_BRANCH        The branch to deploy (default main).
#     SOHO_ANY_BRANCH    1 = staging mode: switch the checkout to SOHO_BRANCH
#                        even when that isn't a fast-forward (a different or
#                        rebased branch). Refused for /var/www/soho.
#     SOHO_SETTINGS      The Django settings for manage.py commands (default
#                        config.settings.prod; staging's is config.settings.staging).
#     SOHO_HEALTH_URL    Gunicorn's address for the direct check (default
#                        http://127.0.0.1:8000; staging's is :8001).
#     SOHO_HEALTH_HOST   The site's host name: the Host header for the direct
#                        check and the name nginx is asked for (default: the
#                        host of SITE_URL in the app's .env, so the cutover's
#                        .env change moves the check too; soho.tazcomputer.com
#                        when .env has no SITE_URL; must be in ALLOWED_HOSTS).
#     SOHO_HEALTH_NETRC  The nginx basic-auth login, needed only while the site
#                        is behind basic auth (default
#                        /etc/soho/healthcheck.netrc, readable by root only),
#                        one line per host:
#                            machine soho.tazcomputer.com login USER password PASS
#                        curl sends a login only to its own host. Without the
#                        file the check through nginx still runs; a 401 there
#                        means the site needs this login.

set -Eeuo pipefail  # -E: the ERR trap also fires inside helper functions

PROD_APP_DIR=/var/www/soho
APP_DIR="${SOHO_APP_DIR:-$PROD_APP_DIR}"
APP_DIR="${APP_DIR%/}"
APP_USER=www-data
SERVICE="${SOHO_SERVICE:-soho.service}"
SETTINGS="${SOHO_SETTINGS:-config.settings.prod}"
BRANCH="${SOHO_BRANCH:-main}"
ANY_BRANCH="${SOHO_ANY_BRANCH:-0}"
PYTHON="$APP_DIR/.venv/bin/python"
PIP="$APP_DIR/.venv/bin/pip"
REQUIREMENTS=requirements/production.txt
HEALTH_URL="${SOHO_HEALTH_URL:-http://127.0.0.1:8000}"
HEALTH_URL="${HEALTH_URL%/}"
HEALTH_HOST=""  # set in main() from SOHO_HEALTH_HOST or SITE_URL (see health_host)
HEALTH_NETRC="${SOHO_HEALTH_NETRC:-/etc/soho/healthcheck.netrc}"
DB_BACKUP_DIR="$APP_DIR/backups/pre-migrate"
DB_BACKUPS_KEPT=10
DB_BACKUP=""
LOG_FILE="$APP_DIR/logs/deploy.log"
LOCK_FILE="/tmp/$(basename "$APP_DIR")-deploy.lock"  # one per install: /tmp/soho-deploy.lock for production

PREV_COMMIT=""
NEW_COMMIT=""
RESTARTED=false  # set once the service has been restarted, for the failure message

as_app() { sudo -u "$APP_USER" "$@"; }
manage() { as_app env DJANGO_SETTINGS_MODULE="$SETTINGS" "$PYTHON" manage.py "$@"; }  # named, never assumed
step()   { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()    { printf '\n\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
warn()   { printf '\033[33m! %s\033[0m\n' "$*" >&2; }

# app_env NAME DEFAULT: NAME's value from the app's .env (read as the app user; surrounding quotes dropped), else
# DEFAULT. backup_db keeps its own copy because it runs in a separate shell as the app user.
app_env() {
    local v
    v=$(as_app grep -m1 "^$1=" "$APP_DIR/.env" 2>/dev/null | cut -d= -f2- \
        | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true)
    echo "${v:-$2}"
}

# health_host: the host the health check asks for. SOHO_HEALTH_HOST wins; else SITE_URL's host from .env (scheme,
# path and port dropped), so changing SITE_URL at the cutover moves the check with it (2026-12-08).
health_host() {
    if [[ -n ${SOHO_HEALTH_HOST:-} ]]; then echo "$SOHO_HEALTH_HOST"; return; fi
    local host
    host=$(app_env SITE_URL '')
    host=${host#*://}
    host=${host%%/*}
    host=${host%%:*}
    echo "${host:-soho.tazcomputer.com}"
}

# Dump the database before migrating (AGENTS.md: the deploy takes a pg_dump before migrate). Runs as the app user,
# reading the connection from .env there, so the password is never on a command line or in this script's output.
backup_db() {
    DB_BACKUP="$DB_BACKUP_DIR/$(date '+%Y%m%d-%H%M%S')-${PREV_COMMIT:0:7}.dump"
    as_app bash -s "$APP_DIR" "$DB_BACKUP" <<'DUMP'
set -euo pipefail
cd "$1"
envval() { local v; v=$(grep -m1 "^$1=" .env | cut -d= -f2- | sed -E 's/^["'"'"'](.*)["'"'"']$/\1/' || true); echo "${v:-$2}"; }
umask 077
mkdir -p "$(dirname "$2")"
PGPASSWORD="$(envval DB_PASSWORD '')" pg_dump -Fc -f "$2.partial" -h "$(envval DB_HOST localhost)" \
    -p "$(envval DB_PORT 5432)" -U "$(envval DB_USER soho_user)" "$(envval DB_NAME soho_db)"
mv "$2.partial" "$2"
DUMP
    echo "Saved $DB_BACKUP ($(as_app du -h "$DB_BACKUP" | cut -f1))"
    # Keep the newest few; older ones are covered by the nightly off-server backup.
    as_app find "$DB_BACKUP_DIR" -maxdepth 1 -name '*.dump' -printf '%f\n' | sort -r \
        | tail -n +$((DB_BACKUPS_KEPT + 1)) | while read -r old; do as_app rm -f "$DB_BACKUP_DIR/$old"; done
}

# check NAME URL [curl args…]: 2xx/3xx within a few tries, else print what came back and fail.
check() {
    local name=$1 url=$2 code=""
    shift 2
    for _ in 1 2 3 4 5; do
        code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$@" "$url" || true)
        [[ $code =~ ^[23] ]] && break
        sleep 2
    done
    if [[ $code =~ ^[23] ]]; then
        printf '  %-12s HTTP %s\n' "$name" "$code"
    else
        printf '  %-12s HTTP %s\n' "$name" "${code:-no response}" >&2
        return 1
    fi
}

log_result() {
    local status=$1
    printf '%s  %-8s  %s  %s -> %s\n' \
        "$(date '+%Y-%m-%d %H:%M:%S')" "$status" "${SUDO_USER:-$USER}" \
        "${PREV_COMMIT:0:7}" "${NEW_COMMIT:0:7}" \
        | as_app tee -a "$LOG_FILE" >/dev/null || true
}

# Once the checkout has moved, any failure prints how to get back.
on_failure() {
    log_result FAILED
    local head
    head=$(as_app git rev-parse HEAD 2>/dev/null || true)
    if [[ -n $PREV_COMMIT && $head == "$PREV_COMMIT" ]]; then
        local service_note="and the service was not restarted"
        $RESTARTED && service_note="(the service was restarted on that same code)"
        cat >&2 <<EOF

Deploy FAILED without changing the code — the server is still on ${PREV_COMMIT:0:7}
$service_note. Nothing to roll back; fix the error above and re-run.
EOF
    elif [[ -n $PREV_COMMIT && $PREV_COMMIT != "$NEW_COMMIT" ]]; then
        cat >&2 <<EOF

Deploy FAILED after the code was updated (${PREV_COMMIT:0:7} -> ${NEW_COMMIT:0:7}).

To roll back the code:
    cd $APP_DIR
    sudo -u $APP_USER git reset --hard $PREV_COMMIT
    sudo systemctl restart $SERVICE

If migrations ran in this deploy, reverse them first (while still on the new
code) with:  sudo -u $APP_USER $PYTHON manage.py migrate <app> <previous_migration>
EOF
        if [[ $ANY_BRANCH == 1 ]]; then
            echo "On staging it's usually simpler to refresh from production: scripts/refresh_staging.sh" >&2
        fi
        if [[ -n $DB_BACKUP ]]; then
            cat >&2 <<EOF

The database as it was before this deploy's migrations is in:
    $DB_BACKUP
Restore it only if reversing the migrations isn't enough (take a fresh pg_dump first):
    sudo -u $APP_USER pg_restore --clean --if-exists --no-owner -d <DB_NAME from .env> $DB_BACKUP
EOF
        fi
    fi
}

# Everything lives in main() so bash parses the whole script before running
# it — `git pull` may rewrite this file mid-deploy. Changes to this script
# take effect on the next run.
main() {
    local force=false
    case "${1:-}" in
        --force) force=true ;;
        "") ;;
        *) die "Unknown option: $1 (usage: deploy.sh [--force])" ;;
    esac

    if [[ $ANY_BRANCH == 1 && $APP_DIR == "$PROD_APP_DIR" ]]; then
        die "SOHO_ANY_BRANCH is for staging only; production deploys main by fast-forward."
    fi
    cd "$APP_DIR" || die "No install at $APP_DIR."

    exec 9>"$LOCK_FILE"
    flock -n 9 || die "Another deploy is already running."

    step "Checking server checkout ($APP_DIR)"
    local branch
    branch=$(as_app git rev-parse --abbrev-ref HEAD)
    if [[ $ANY_BRANCH != 1 ]]; then
        [[ $branch == "$BRANCH" ]] || die "Server is on branch '$branch', expected '$BRANCH'."
    fi

    # staticfiles/ is still tracked in git but rewritten by collectstatic, so ignore it.
    local dirty
    dirty=$(as_app git status --porcelain --untracked-files=no -- . ':!staticfiles')
    [[ -z $dirty ]] || die "Server has uncommitted changes — resolve before deploying:
$dirty"

    step "Fetching origin/$BRANCH"
    as_app git fetch --quiet origin "$BRANCH"
    PREV_COMMIT=$(as_app git rev-parse HEAD)
    NEW_COMMIT=$(as_app git rev-parse "origin/$BRANCH")

    if [[ $PREV_COMMIT == "$NEW_COMMIT" && $branch == "$BRANCH" ]]; then
        if ! $force; then
            echo "Already up to date at ${PREV_COMMIT:0:7}. Use --force to re-run all steps."
            exit 0
        fi
        echo "Already at ${PREV_COMMIT:0:7} — re-running steps (--force)."
    elif as_app git merge-base --is-ancestor HEAD "origin/$BRANCH"; then
        echo "Incoming commits:"
        as_app git --no-pager log --oneline --no-decorate "HEAD..origin/$BRANCH"
    elif [[ $ANY_BRANCH == 1 ]]; then
        echo "Switching from $branch (${PREV_COMMIT:0:7}) to $BRANCH (${NEW_COMMIT:0:7}). Latest on $BRANCH:"
        as_app git --no-pager log --oneline --no-decorate -5 "origin/$BRANCH"
    else
        die "origin/$BRANCH is not a fast-forward of the server checkout. Investigate manually."
    fi

    trap on_failure ERR

    step "Updating code"
    # Older commits tracked staticfiles/, which collectstatic rewrites. Discard
    # any such edits so the merge can't be blocked; collectstatic regenerates
    # them below. (No-op once staticfiles/ is untracked.)
    as_app git checkout -- staticfiles 2>/dev/null || true
    if [[ $ANY_BRANCH == 1 ]]; then
        # Staging: the checkout becomes exactly origin/$BRANCH, whatever it was on before (the dirty check above
        # has already refused local changes).
        as_app git checkout --quiet -B "$BRANCH" "origin/$BRANCH"
    else
        as_app git merge --ff-only --quiet "origin/$BRANCH"
    fi

    if $force || ! as_app git diff --quiet "$PREV_COMMIT" "$NEW_COMMIT" -- requirements/; then
        step "Installing requirements ($REQUIREMENTS)"
        # --no-cache-dir: www-data cannot write /var/www/.cache
        as_app "$PIP" install --quiet --no-cache-dir -r "$REQUIREMENTS"
    else
        echo "Requirements unchanged — skipping pip install."
    fi

    step "Running Django deploy checks"
    manage check --deploy --fail-level ERROR

    step "Applying migrations"
    if manage migrate --check >/dev/null 2>&1; then
        echo "No migrations to apply."
    else
        echo "Pending:"
        manage showmigrations --plan | grep '^\[ \]' || true
        step "Backing up the database before migrating"
        backup_db
        step "Migrating"
        manage migrate --noinput
    fi

    step "Ensuring cache table exists"
    manage createcachetable

    step "Collecting static files"
    manage collectstatic --noinput

    step "Restarting $SERVICE"
    sudo systemctl restart "$SERVICE"
    RESTARTED=true
    sleep 3
    systemctl is-active --quiet "$SERVICE" \
        || { sudo systemctl status "$SERVICE" --no-pager -n 20 || true; false; }

    HEALTH_HOST=$(health_host)
    step "Health check: Gunicorn directly ($HEALTH_URL, as $HEALTH_HOST)"
    # X-Forwarded-Proto mimics nginx so Django treats the request as https.
    local direct=(-H "Host: $HEALTH_HOST" -H "X-Forwarded-Proto: https")
    check "home page" "$HEALTH_URL/" "${direct[@]}"
    check "/healthz/" "$HEALTH_URL/healthz/" "${direct[@]}"

    step "Health check: through nginx (https://$HEALTH_HOST)"
    # Ask this server's nginx for the site by name. The basic-auth login (read by root, never printed) is passed only
    # when the file exists, and curl sends it only to the host it names.
    local site="https://$HEALTH_HOST" home stylesheet
    local via_nginx=(--resolve "$HEALTH_HOST:443:127.0.0.1")
    if sudo test -r "$HEALTH_NETRC"; then
        via_nginx+=(--netrc-file "$HEALTH_NETRC")
    else
        echo "  (no $HEALTH_NETRC: a 401 below means this site is behind basic auth and needs that login)"
    fi
    nginx_check() { sudo bash -c "$(declare -f check); check \"\$@\"" _ "$@" "${via_nginx[@]}"; }
    home=$(sudo curl -s --max-time 10 "${via_nginx[@]}" "$site/" || true)
    stylesheet=$(grep -oE '/static/dist/output\.[0-9a-f]{12}\.css' <<<"$home" | head -1 || true)
    nginx_check "home page" "$site/"
    [[ -n $stylesheet ]] || { echo "  stylesheet   not linked from the home page" >&2; false; }
    nginx_check "stylesheet" "$site$stylesheet"
    nginx_check "/healthz/" "$site/healthz/"

    trap - ERR
    log_result OK

    step "Pruning hashed static files older than a week"
    manage prune_static --days 7 || warn "Pruning failed; the deploy itself succeeded."
    printf '\n\033[32m✓ Deployed %s\033[0m (%s)\n' \
        "$(as_app git --no-pager log -1 --format='%h %s')" "$(cat VERSION)"
}

main "$@"
