#!/usr/bin/env bash
set -euo pipefail
umask 077

repo_url=https://github.com/Randevough/Aksaranetra-GCP.git
branch=refs/heads/development
health_url=https://staging.rafifernanda.site/api/health
state_dir=/var/lib/aksaranetra-staging
env_file=/etc/aksaranetra-staging/staging.env

test -r "$env_file"
mkdir -p "$state_dir/releases" "$state_dir/backups"
exec 9>"$state_dir/deploy.lock"
flock -w 300 9

sha=${1:?Supply the commit that passed CI}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
if [[ -f "$state_dir/deployed" && $(<"$state_dir/deployed") == "$sha" ]]; then
  exit 0
fi

cache="$state_dir/git"
if [[ ! -d "$cache/objects" ]]; then
  git init --bare "$cache"
fi
git -C "$cache" fetch --depth=1 --no-tags "$repo_url" "$branch"
if [[ $(git -C "$cache" rev-parse FETCH_HEAD) != "$sha" ]]; then
  printf 'Development moved during fetch; waiting for CI for the new commit\n'
  exit 0
fi

release="$state_dir/releases/$sha"
if [[ ! -d "$release" ]]; then
  git -C "$cache" worktree add --detach "$release" "$sha"
fi
[[ $(git -C "$release" rev-parse HEAD) == "$sha" ]]

export STAGING_IMAGE_TAG="$sha"
export STAGING_COMMIT="$sha"
export DOCKER_BUILDKIT=1
compose=(docker compose --project-name aksaranetra-staging --env-file "$env_file" -f "$release/infra/staging/compose.yaml")
"${compose[@]}" config --quiet

# Commit-tagged images accumulate on this small, dedicated staging VM. Keep
# images used by running containers, then drop only unused images. Preserve
# BuildKit cache unless free space is critically low so normal deploys stay fast.
docker image prune --all --force >/dev/null
available_kb=$(df -Pk "$state_dir" | awk 'NR == 2 {print $4}')
if (( available_kb < 4194304 )); then
  docker builder prune --all --force >/dev/null
  available_kb=$(df -Pk "$state_dir" | awk 'NR == 2 {print $4}')
fi
(( available_kb >= 2097152 )) || {
  printf 'Staging needs at least 2 GiB free before image builds; available: %s KiB\n' "$available_kb" >&2
  exit 1
}

"${compose[@]}" build frontend
available_kb=$(df -Pk "$state_dir" | awk 'NR == 2 {print $4}')
if (( available_kb < 3145728 )); then
  docker builder prune --all --force >/dev/null
fi
"${compose[@]}" build api

if [[ $(git ls-remote --exit-code "$repo_url" "$branch" | cut -f1) != "$sha" ]]; then
  printf 'Development moved during build; leaving the current deployment running\n'
  exit 0
fi

"${compose[@]}" up -d --wait --wait-timeout 90 postgres
"${compose[@]}" stop worker api
backup="$state_dir/backups/$sha.dump"
if [[ ! -s "$backup" ]]; then
  "${compose[@]}" exec -T postgres pg_dump -U aksaranetra_staging -Fc aksaranetra_staging > "$backup.tmp"
  mv "$backup.tmp" "$backup"
fi
"${compose[@]}" run --rm migrate
"${compose[@]}" up -d --wait --wait-timeout 120
curl --fail --silent --show-error --max-time 10 --retry 6 --retry-delay 4 --retry-all-errors "$health_url" |
  python3 -c 'import json, sys; sys.exit(0 if json.load(sys.stdin).get("ok") is True else 1)'
served_sha=$(curl --fail --silent --show-error --head --max-time 10 --retry 3 --retry-delay 2 --retry-all-errors \
  https://staging.rafifernanda.site/ | tr -d '\r' | awk -F': ' 'tolower($1) == "x-aksaranetra-commit" {print $2}')
[[ "$served_sha" == "$sha" ]]
printf '%s\n' "$sha" > "$state_dir/deployed.tmp"
mv "$state_dir/deployed.tmp" "$state_dir/deployed"
printf 'Staging deployed and healthy at %s\n' "$sha"
