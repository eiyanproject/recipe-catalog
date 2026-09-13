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
git clone https://github.com/eiyanproject/recipe-catalog /opt/recipe-catalog
cd /opt/recipe-catalog
./scripts/install.sh          # add --slim on a 1 GB container
```

`install.sh` checks Docker, disk and RAM, generates a random
`POSTGRES_PASSWORD` into `.env` (mode 600), builds, downloads the corpus,
ingests, enriches, deletes the raw CSVs and starts the stack. It is
idempotent: re-running skips the ingest when the database already holds
recipes, so it doubles as a repair command. Force a reload with `--reingest`.

Budget **about 90 minutes unattended** for a first run — ~63 min ingest plus
~25 min USDA enrichment. The box is busy throughout.

## Updating

```bash
./scripts/update.sh              # pull, rebuild, re-apply migrations, restart
./scripts/update.sh --tokens     # + rebuild the pantry word index (~4 min)
./scripts/update.sh --enrich     # + re-run USDA matching (~25 min)
./scripts/update.sh --no-pull    # rebuild the working tree as-is
```

The corpus is never touched by `update.sh`. Migrations are
`CREATE ... IF NOT EXISTS`, so re-applying them is a no-op on a current schema
and picks up anything new. It refuses to pull over a dirty working tree.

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
