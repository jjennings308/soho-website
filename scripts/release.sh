#!/usr/bin/env bash
#
# Deploy what's on `main` to production (standards-alignment S4). Work reaches `main` by pull request once CI
# passes; this script only checks your checkout matches origin/main and runs the deploy on the VPS over SSH.
# (Until S4 it also fast-forwarded main to the old `dev` branch; that branch is no longer used.)
#
# Run locally from anywhere in the repo:
#     scripts/release.sh            # checks, then runs scripts/deploy.sh on the VPS
#     scripts/release.sh --deploy   # the same (kept for old habits)
#
# Environment:
#     SOHO_SSH   SSH target, e.g. james@209.46.125.163 (put it in your .envrc)

set -euo pipefail

VPS_DEPLOY=/var/www/soho/scripts/deploy.sh

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()  { printf '\n\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

main() {
    for arg in "$@"; do
        case "$arg" in
            --deploy) ;;
            *) die "Unknown option: $arg (usage: release.sh [--deploy])" ;;
        esac
    done
    [[ -n ${SOHO_SSH:-} ]] || die "Set SOHO_SSH, e.g. SOHO_SSH=james@209.46.125.163 (your .envrc is a good place)."

    cd "$(git rev-parse --show-toplevel)"

    step "Checking main matches GitHub"
    git fetch --quiet origin
    [[ $(git rev-parse --abbrev-ref HEAD) == main ]] || die "Switch to main first (git checkout main && git pull)."
    [[ $(git rev-parse main) == $(git rev-parse origin/main) ]] \
        || die "Local main and origin/main differ — pull (or open a pull request for local commits) first."

    step "Ready to deploy $(git --no-pager log -1 --format='%h %s' main)"
    read -r -p "Deploy this to production? [y/N] " answer
    [[ $answer == [yY] ]] || die "Aborted — nothing deployed."

    step "Deploying on $SOHO_SSH"
    ssh -t "$SOHO_SSH" "$VPS_DEPLOY"
}

main "$@"
