#!/usr/bin/env bash
# One-shot local setup: database up, data down, ingest, enrich.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> starting postgres"
docker compose up -d db
until docker compose exec -T db pg_isready -U recipes -d recipes >/dev/null 2>&1; do
  sleep 2
done

echo "==> downloading datasets"
./scripts/download.sh foodcom

echo "==> ingesting (about 10 minutes)"
python ingest/load.py --source foodcom --root data/raw

echo "==> enriching with USDA nutrition"
python ingest/enrich_nutrition.py

echo "==> done. start the API with:"
echo "    uvicorn app.main:app --app-dir api --reload"
