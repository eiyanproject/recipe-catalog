# Deploying on a minimal LXC

Target: a Proxmox LXC running Docker, hosting Postgres + the API/SPA container.

## Sizing

Measured against the full Food.com corpus (231,636 recipes, 2.1M ingredients,
1.13M reviews).

| Profile | RAM | vCPU | Disk | Works for |
|---|---|---|---|---|
| Minimum | 1 GB | 1 | 8 GB | Serving only, `--skip-review-text`, slower cold queries |
| **Recommended** | **2 GB** | **2** | **12 GB** | Full corpus with review text, ingest in place |
| Comfortable | 4 GB | 2 | 20 GB | Room for a second dataset and pgvector later |

Disk breakdown at the recommended profile:

| Item | Size |
|---|---|
| Postgres data (full, with review text) | **1.78 GB** (measured) |
| Postgres data (`--skip-review-text`) | ~1.1 GB |
| Raw CSVs during ingest (deletable after) | 644 MB |
| Docker images (postgres:16-alpine + app) | ~450 MB |
| WAL + headroom | ~2 GB |

The raw CSVs are only needed while ingesting. Delete `data/raw/*.csv`
afterwards and reclaim 644 MB.

## Create the container

An **unprivileged** LXC is fine; Docker inside it needs nesting and keyctl.

```bash
pct create 210 local:vztmpl/debian-12-standard_12.7-1_amd64.tar.zst \
  --hostname recipes --cores 2 --memory 2048 --swap 512 \
  --rootfs local-lvm:12 --unprivileged 1 \
  --features nesting=1,keyctl=1 \
  --net0 name=eth0,bridge=vmbr0,ip=dhcp \
  --onboot 1
pct start 210
```

Then inside (`pct enter 210`):

```bash
apt update && apt install -y ca-certificates curl git
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/debian $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  > /etc/apt/sources.list.d/docker.list
apt update && apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
```

## Deploy

```bash
git clone <your-remote> /opt/recipe-catalog && cd /opt/recipe-catalog
cp .env.example .env
# set POSTGRES_PASSWORD, and PUBLIC_ONLY=true if this is internet-facing
docker compose -f docker-compose.prod.yml up -d --build
```

## Ingest on the box

```bash
mkdir -p data/raw && cd data/raw
curl -L -o food-com.zip \
  "https://www.kaggle.com/api/v1/datasets/download/shuyangli94/food-com-recipes-and-user-interactions"
unzip -o food-com.zip RAW_recipes.csv RAW_interactions.csv && rm food-com.zip
cd ../..

docker compose -f docker-compose.prod.yml run --rm \
  -v "$PWD/data:/data" \
  -e DATABASE_URL="postgresql://recipes:$POSTGRES_PASSWORD@db:5432/recipes" \
  app python ingest/load.py --source foodcom --root /data/raw --skip-review-text

docker compose -f docker-compose.prod.yml run --rm \
  -e DATABASE_URL="postgresql://recipes:$POSTGRES_PASSWORD@db:5432/recipes" \
  app python ingest/enrich_nutrition.py

rm -f data/raw/*.csv
```

Measured ingest: **63 minutes** end to end, peaking around 700 MB RSS for the
Python process (the external_id → id map plus COPY buffers). The two slowest
stages are the tag resolution (~16 min, a DISTINCT over 4.1M staged rows) and
the weighted `search_doc` build (~8 min). Raising `PG_WORK_MEM` for the load
helps the first; the loader already raises it per-statement.

On a 1 GB container, run the ingest with the app container stopped, or ingest
from your workstation against the exposed port.

## Postgres tuning by profile

Set these in `.env`:

| Variable | 1 GB | 2 GB | 4 GB |
|---|---|---|---|
| `PG_SHARED_BUFFERS` | 128MB | 256MB | 512MB |
| `PG_CACHE_SIZE` | 384MB | 768MB | 2GB |
| `PG_WORK_MEM` | 8MB | 16MB | 32MB |
| `PG_MAINT_MEM` | 96MB | 192MB | 512MB |
| `DB_MEM_LIMIT` | 600M | 1200M | 2500M |
| `APP_MEM_LIMIT` | 300M | 400M | 600M |
| `WORKERS` | 1 | 1 | 2 |

`PG_MAINT_MEM` is the one that matters during ingest — it sets how fast the
GIN index build runs. Raise it temporarily for the load, then lower it.

## Public vs private

The corpus mixes licenses, so the same image serves both cases:

- `PUBLIC_ONLY=false` — everything, including Food.com. **Homelab only.**
- `PUBLIC_ONLY=true` — restricts every query to sources flagged
  `commercial_ok`. Food.com is flagged `false` because the Kaggle upload
  states no license, so a public instance shows nothing until you ingest a
  cleanly-licensed source (Wikibooks Cookbook, or TheMealDB with a supporter
  key).

This is enforced in SQL on every endpoint, not in the UI.

## Behind Cloudflare Tunnel

Matches the existing eiyanproject.com setup — no ports exposed.

```yaml
# ~/.cloudflared/config.yml
ingress:
  - hostname: recipes.example.com
    service: http://localhost:8000
  - service: http_status:404
```

Then set `APP_PORT=8000` and bind it to localhost only by changing the compose
port mapping to `"127.0.0.1:8000:8000"`.

## Backup

```bash
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U recipes -Fc recipes > recipes-$(date +%F).dump
```

~400 MB compressed. The database is fully reproducible from the public CSVs,
so backing it up is a convenience, not a necessity — though a rebuild is
**~63 minutes** for the ingest plus ~27 minutes for the USDA enrichment, so
in practice the dump is worth keeping.
