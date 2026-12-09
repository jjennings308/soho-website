#!/usr/bin/env bash
#
# Deploy a pushed branch to staging (soho.tazcomputer.com) from your laptop. Cutover plan Phase 3, step 4.
# Like release.sh: checks here, then the work runs on the VPS over SSH, using production's reviewed copies of the
# scripts in /var/www/soho/scripts/.
#
#     scripts/stage.sh my-feature              # deploy a branch that's on GitHub
#     scripts/stage.sh my-feature --refresh    # fresh copy of production's data and media first
#     scripts/stage.sh main                    # put staging back on main
#     scripts/stage.sh my-feature --force      # re-run every deploy step even if staging is up to date
#
# --refresh restores production's data without migrating (refresh_staging.sh --no-start), then the deploy migrates
# with the branch's own code. Use it when moving staging off a branch that added migrations, or to see production's
# latest content. Without it, staging keeps its current data.
#
# Environment:
#     SOHO_SSH   SSH target, e.g. james@209.46.125.163 (put it in your .envrc)

set -euo pipefail

VPS_SCRIPTS=/var/www/soho/scripts

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die()  { printf '\n\033[31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

main() {
    local branch="" refresh=false force=false
    for arg in "$@"; do
        case "$arg" in
            --refresh) refresh=true ;;
            --force) force=true ;;
            -*) die "Unknown option: $arg (usage: stage.sh <branch> [--refresh] [--force])" ;;
            *) [[ -z $branch ]] || die "One branch at a time (got '$branch' and '$arg')."; branch=$arg ;;
        esac
    done
    [[ -n $branch ]] || die "Name the branch to deploy, e.g. scripts/stage.sh my-feature (or main)."
    [[ $branch =~ ^[A-Za-z0-9._/-]+$ ]] || die "Not a branch name: '$branch'."
    [[ -n ${SOHO_SSH:-} ]] || die "Set SOHO_SSH, e.g. SOHO_SSH=james@209.46.125.163 (your .envrc is a good place)."

    cd "$(git rev-parse --show-toplevel)"

    step "Checking $branch is on GitHub"
    git fetch --quiet origin
    local remote
    remote=$(git rev-parse --verify --quiet "refs/remotes/origin/$branch") \
        || die "There's no '$branch' on GitHub. Push it first: git push -u origin $branch"
    if git rev-parse --verify --quiet "refs/heads/$branch" >/dev/null; then
        [[ $(git rev-parse "refs/heads/$branch") == "$remote" ]] \
            || die "Your local '$branch' and GitHub's differ. Push (or pull) first, so staging gets what you see."
    fi

    local commands deploy_args=("$branch")
    if $refresh; then
        # The refresh leaves staging stopped and unmigrated; --force makes the deploy migrate and start it even
        # when the branch hasn't changed.
        commands="$VPS_SCRIPTS/refresh_staging.sh --yes --no-start && $VPS_SCRIPTS/deploy_staging.sh $branch --force"
    else
        $force && deploy_args+=(--force)
        commands="$VPS_SCRIPTS/deploy_staging.sh ${deploy_args[*]}"
    fi

    step "Ready to deploy $(git --no-pager log -1 --format='%h %s' "$remote") to staging"
    if $refresh; then
        echo "Staging's database and media will be replaced with copies of production's first."
    fi
    local answer=""
    read -r -p "Deploy $branch to staging (soho.tazcomputer.com)? [y/N] " answer || true
    [[ $answer == [yY] ]] || die "Aborted — nothing deployed."

    step "Deploying on $SOHO_SSH"
    ssh -t "$SOHO_SSH" "$commands"
}

main "$@"
