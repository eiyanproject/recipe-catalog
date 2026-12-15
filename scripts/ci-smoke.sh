#!/usr/bin/env bash
# Builds the production stack (docker-compose.prod.yml) under a throwaway
# project name, applies the migrations to its empty database, and runs
# scripts/smoke.sh against it from a container on the stack's own network.
# Nothing is published on a host port. Removes everything, volumes too, at
# the end. For CI (the smoke job in .github/workflows/ci.yml) and locally:
#
#   scripts/ci-smoke.sh
#
# Needs docker with the compose plugin. No corpus is loaded, so the search
# check accepts an empty result (SMOKE_ALLOW_EMPTY=1).
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
project=rc-smoke-$$
tmp=$(mktemp -d)
env_file=$tmp/env
override=$tmp/override.yml
compose=(docker compose -p "$project" --env-file "$env_file" -f "$root/docker-compose.prod.yml" -f "$override")

# A throwaway password for a database that lives only for this run.
printf 'POSTGRES_PASSWORD=smoke-%s\n' "$RANDOM$RANDOM" > "$env_file"
# No host port: the check runs on the stack's network.
printf 'services:\n  app:\n    ports: !reset []\n' > "$override"

cleanup() {
  # --rmi local: the app image built here goes too (the CI box's disk is shared).
  "${compose[@]}" down -v --rmi local --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT

echo "==> build"
GIT_COMMIT=$(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo unknown)
export GIT_COMMIT
"${compose[@]}" build --quiet app

echo "==> database and migrations"
"${compose[@]}" up -d --wait db
for f in "$root"/ingest/migrations/*.sql; do
  "${compose[@]}" exec -T db psql -q -v ON_ERROR_STOP=1 -U recipes -d recipes < "$f" >/dev/null
  echo "  applied $(basename "$f")"
done

echo "==> start"
"${compose[@]}" up -d app

echo "==> smoke"
# The script goes in on stdin: no bind mount, so this works from a container
# with the Docker socket too. alpine + bash + curl: a few MB on the CI box.
if ! docker run --rm -i --network "${project}_default" -e SMOKE_ALLOW_EMPTY=1 \
     alpine:latest sh -c 'apk add -q bash curl && bash -s -- http://app:8000' < "$root/scripts/smoke.sh"; then
  echo "--- app log (last 20 lines)"
  "${compose[@]}" logs --tail 20 app
  exit 1
fi
