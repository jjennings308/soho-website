#!/usr/bin/env bash
#
# Deploy a branch to staging (soho.tazcomputer.com, /var/www/soho-staging). Cutover plan Phase 3, step 2.
#
# Run on the VPS as your normal (sudo-capable) login user, or from your laptop through scripts/stage.sh:
#     /var/www/soho/scripts/deploy_staging.sh                 # deploy main
#     /var/www/soho/scripts/deploy_staging.sh my-branch       # deploy a pushed branch
#     /var/www/soho/scripts/deploy_staging.sh my-branch --force
#
# It runs production's copy of deploy.sh (the reviewed one on main), not the copy in the staging checkout, so a
# feature branch never changes the script that deploys it. Staging's settings below; deploy.sh does the rest
# (SOHO_ANY_BRANCH=1 lets it switch branches). The health check uses SITE_URL from staging's .env.

set -euo pipefail

DEPLOY=/var/www/soho/scripts/deploy.sh

die() { printf '\n\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

branch=main
force=()
for arg in "$@"; do
    case "$arg" in
        --force) force=(--force) ;;
        -*) die "Unknown option: $arg (usage: deploy_staging.sh [branch] [--force])" ;;
        *) branch=$arg ;;
    esac
done
[[ $branch =~ ^[A-Za-z0-9._/-]+$ ]] || die "Not a branch name: '$branch'."

SOHO_APP_DIR=/var/www/soho-staging \
SOHO_SERVICE=soho-staging.service \
SOHO_SETTINGS=config.settings.staging \
SOHO_HEALTH_URL=http://127.0.0.1:8001 \
SOHO_ANY_BRANCH=1 \
SOHO_BRANCH="$branch" \
    exec "$DEPLOY" "${force[@]}"
