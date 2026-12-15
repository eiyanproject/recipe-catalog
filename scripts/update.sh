#!/usr/bin/env bash
# Update an existing deployment: pull, rebuild, apply migrations, restart.
#
#   ./scripts/update.sh            # code only — the corpus is left alone
#   ./scripts/update.sh --enrich   # also re-run USDA nutrition matching
#   ./scripts/update.sh --tokens   # also rebuild the pantry word index
#   ./scripts/update.sh --no-pull  # rebuild from the working tree as-is
#
# The corpus is never re-ingested here; that is install.sh --reingest.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$PWD"
COMPOSE="docker compose -f docker-compose.prod.yml"
PULL=1
ENRICH=0
TOKENS=0

for a in "$@"; do
  case "$a" in
    --enrich) ENRICH=1 ;;
    --tokens) TOKENS=1 ;;
    --no-pull) PULL=0 ;;
    -h|--help)
      echo "usage: $0 [--enrich] [--tokens] [--no-pull]"
      exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '\n\033[36m==>\033[0m %s\n' "$*"; }
die() { printf '\n\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

[ -f .env ] || die ".env missing — run scripts/install.sh first."
# shellcheck disable=SC1091
set -a; . ./.env; set +a
DSN="postgresql://${POSTGRES_USER:-recipes}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB:-recipes}"

BEFORE=$(git rev-parse --short HEAD 2>/dev/null || echo "unknown")

if [ "$PULL" -eq 1 ]; then
  say "Pulling"
  if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
    die "working tree is dirty. Commit, stash, or re-run with --no-pull."
  fi
  git pull --ff-only
  AFTER=$(git rev-parse --short HEAD)
  if [ "$BEFORE" = "$AFTER" ]; then
    echo "  already up to date at $AFTER"
  else
    echo "  $BEFORE -> $AFTER"
    git --no-pager log --oneline "$BEFORE..$AFTER" | sed 's/^/    /'
  fi
fi

say "Rebuilding"
GIT_COMMIT=$(git rev-parse --short HEAD 2>/dev/null || echo unknown)
export GIT_COMMIT
$COMPOSE build app

say "Ensuring the database is up"
$COMPOSE up -d db
for i in $(seq 1 45); do
  $COMPOSE exec -T db pg_isready -U "${POSTGRES_USER:-recipes}" -d "${POSTGRES_DB:-recipes}" >/dev/null 2>&1 && break
  [ "$i" = 45 ] && die "database did not become ready"
  sleep 2
done

# Migrations are CREATE ... IF NOT EXISTS, so re-applying them is a no-op on an
# up-to-date schema and adds anything new without touching the loaded corpus.
say "Applying migrations"
# -T: without it compose allocates a TTY and the heredoc never reaches python.
$COMPOSE run --rm -T -e DATABASE_URL="$DSN" app python - <<'PY'
import os, glob, psycopg
mig = sorted(glob.glob("ingest/migrations/*.sql"))
with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    for path in mig:
        with open(path, encoding="utf-8") as fh, conn.cursor() as cur:
            cur.execute(fh.read())
        conn.commit()
        print("  applied", os.path.basename(path), flush=True)
PY

if [ "$TOKENS" -eq 1 ]; then
  say "Rebuilding the pantry word index (~4 min)"
  $COMPOSE run --rm -e DATABASE_URL="$DSN" app python ingest/build_tokens.py
fi

if [ "$ENRICH" -eq 1 ]; then
  say "Re-running USDA nutrition matching (~25 min)"
  $COMPOSE run --rm -v "$ROOT/data:/data" -e DATABASE_URL="$DSN" \
    app python ingest/enrich_nutrition.py --zip /data/raw/usda_sr_legacy.zip
fi

say "Restarting the app"
$COMPOSE up -d app

PORT="${APP_PORT:-8000}"
for i in $(seq 1 45); do
  curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1 && break
  [ "$i" = 45 ] && die "app did not come back; check: $COMPOSE logs app"
  sleep 2
done

# Dangling images were already handled here; BuildKit's layer cache was not.
# Every rebuild that touches package.json or requirements.txt strands a cache
# entry (~70 MB for an npm one) and nothing else ever reclaims it, so on a box
# that only ever updates code this was the slow leak. The cost of pruning is
# that the next rebuild re-runs npm ci, about 40 s.
say "Reclaiming disk"
FREE_BEFORE=$(df -Pm . | awk 'NR==2 {print $4}')
docker image prune -f >/dev/null 2>&1 || true
docker builder prune -f >/dev/null 2>&1 || true
FREE_AFTER=$(df -Pm . | awk 'NR==2 {print $4}')
echo "  reclaimed $(( FREE_AFTER - FREE_BEFORE )) MB — ${FREE_AFTER} MB free"

say "Up to date"
curl -s "http://127.0.0.1:${PORT}/api/health"; echo
