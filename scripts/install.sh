#!/usr/bin/env bash
# Fresh install on a Debian/Ubuntu LXC (or any Docker host).
#
#   curl -fsSL <raw-url>/scripts/install.sh | bash      # not recommended
#   git clone <repo> /opt/recipe-catalog && cd /opt/recipe-catalog
#   ./scripts/install.sh
#
# Idempotent: safe to re-run. It will not re-ingest if the database already
# holds recipes (pass --reingest to force).
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$PWD"
COMPOSE="docker compose -f docker-compose.prod.yml"
REINGEST=0
SKIP_REVIEW_TEXT="${SKIP_REVIEW_TEXT:-}"

for a in "$@"; do
  case "$a" in
    --reingest) REINGEST=1 ;;
    --slim) SKIP_REVIEW_TEXT="--skip-review-text" ;;
    -h|--help)
      echo "usage: $0 [--reingest] [--slim]"
      echo "  --reingest  reload the corpus even if the database is populated"
      echo "  --slim      drop review prose (~500 MB smaller; ratings are kept)"
      exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '\n\033[36m==>\033[0m %s\n' "$*"; }
die() { printf '\n\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- checks
say "Checking prerequisites"
command -v docker >/dev/null 2>&1 || die "docker not installed. See DEPLOY-LXC.md."
docker compose version >/dev/null 2>&1 || die "docker compose plugin missing."
docker info >/dev/null 2>&1 || die "cannot talk to the docker daemon (is it running? are you in the docker group?)"

FREE_MB=$(df -Pm . | awk 'NR==2 {print $4}')
[ "$FREE_MB" -lt 6000 ] && die "only ${FREE_MB} MB free here; the corpus needs ~6 GB during ingest."
MEM_MB=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 9999)
if [ "$MEM_MB" -lt 1800 ] && [ -z "$SKIP_REVIEW_TEXT" ]; then
  echo "  note: ${MEM_MB} MB RAM detected — consider --slim, and see DEPLOY-LXC.md tuning."
fi
echo "  docker ok · ${FREE_MB} MB free · ${MEM_MB} MB RAM"

# ---------------------------------------------------------------- env
if [ ! -f .env ]; then
  say "Creating .env"
  cp .env.example .env
  PW=$(head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  # BSD/GNU sed differ on -i; write through a temp file instead.
  sed "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${PW}|" .env > .env.tmp && mv .env.tmp .env
  chmod 600 .env
  echo "  generated a random POSTGRES_PASSWORD"
else
  echo "  .env already present — leaving it alone"
fi
# shellcheck disable=SC1091
set -a; . ./.env; set +a
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is empty in .env}"

DSN="postgresql://${POSTGRES_USER:-recipes}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB:-recipes}"

# ---------------------------------------------------------------- build
say "Building images (first run pulls ~400 MB)"
GIT_COMMIT=$(git rev-parse --short HEAD 2>/dev/null || echo unknown)
export GIT_COMMIT
$COMPOSE build

say "Starting database"
$COMPOSE up -d db
for i in $(seq 1 60); do
  $COMPOSE exec -T db pg_isready -U "${POSTGRES_USER:-recipes}" -d "${POSTGRES_DB:-recipes}" >/dev/null 2>&1 && break
  [ "$i" = 60 ] && die "database did not become ready"
  sleep 2
done
echo "  database ready"

# ---------------------------------------------------------------- data
HAVE=$($COMPOSE exec -T db psql -U "${POSTGRES_USER:-recipes}" -d "${POSTGRES_DB:-recipes}" \
        -tAc "SELECT count(*) FROM recipe" 2>/dev/null || echo 0)
HAVE=${HAVE:-0}

if [ "$HAVE" -gt 0 ] && [ "$REINGEST" -eq 0 ]; then
  say "Database already holds $(printf "%'d" "$HAVE" 2>/dev/null || echo "$HAVE") recipes — skipping ingest"
  echo "  re-run with --reingest to reload from scratch"
else
  say "Downloading the corpus (280 MB, no account needed)"
  bash ./scripts/download.sh foodcom
  bash ./scripts/download.sh usda

  say "Ingesting — this takes about an hour, and the box will be busy"
  $COMPOSE run --rm -v "$ROOT/data:/data" -e DATABASE_URL="$DSN" \
    app python ingest/load.py --source foodcom --root /data/raw ${SKIP_REVIEW_TEXT}

  say "Enriching with USDA nutrition (~25 min)"
  $COMPOSE run --rm -v "$ROOT/data:/data" -e DATABASE_URL="$DSN" \
    app python ingest/enrich_nutrition.py --zip /data/raw/usda_sr_legacy.zip || \
    echo "  enrichment failed — the app works without it; re-run scripts/update.sh --enrich"

  say "Reclaiming the raw CSVs"
  rm -f data/raw/*.csv data/raw/food-com.zip   # the USDA zip stays; it is 6 MB and re-used
fi

# ---------------------------------------------------------------- serve
say "Starting the app"
$COMPOSE up -d

PORT="${APP_PORT:-8000}"
for i in $(seq 1 45); do
  curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1 && break
  [ "$i" = 45 ] && die "app did not come up; check: $COMPOSE logs app"
  sleep 2
done

# The web stage pulls node:22-alpine and ~69 MB of node_modules to produce a
# 208 KB bundle. None of it ships in the runtime image, but it all sits in the
# build cache afterwards -- roughly 210 MB that nothing needs again until the
# frontend dependencies change.
say "Reclaiming build cache"
FREE_BEFORE=$(df -Pm . | awk 'NR==2 {print $4}')
docker builder prune -f >/dev/null 2>&1 || true
FREE_AFTER=$(df -Pm . | awk 'NR==2 {print $4}')
echo "  reclaimed $(( FREE_AFTER - FREE_BEFORE )) MB — ${FREE_AFTER} MB free"

say "Done"
curl -s "http://127.0.0.1:${PORT}/api/health"; echo
echo
echo "  Open       http://$(hostname -I 2>/dev/null | awk '{print $1}'):${PORT}"
echo "  Logs       $COMPOSE logs -f app"
echo "  Update     ./scripts/update.sh"
echo
if grep -q '^PUBLIC_ONLY=false' .env 2>/dev/null; then
  echo "  NOTE: PUBLIC_ONLY=false — the Food.com corpus states no licence, so keep"
  echo "        this instance private. Set PUBLIC_ONLY=true before exposing it."
fi
