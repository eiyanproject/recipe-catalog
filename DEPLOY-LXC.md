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
| Container logs (capped: 3 x 10 MB per service) | ≤60 MB |
| Build cache during a build (pruned afterwards) | ~210 MB |
| WAL (`max_wal_size=1GB`) + headroom | ~2 GB |

The raw CSVs are only needed while ingesting. Delete `data/raw/*.csv`
afterwards and reclaim 644 MB.

**Steady state is about 2.3 GB and does not grow.** The corpus is read-only —
there is no write path in the API, and `update.sh` never re-ingests — so the
only things that could creep were the container logs and the BuildKit cache.
Both are now bounded: `docker-compose.prod.yml` caps the logs, and
`install.sh` and `update.sh` prune the cache. The rest of the disk in the
table above is there for a `pct snapshot` rollback point and for the peak of
an `install.sh --reingest`, not for growth.

Note that the rootfs size is a ceiling rather than a reservation on
thin-provisioned storage (`pvesm status --storage local-lvm` showing type
`lvmthin`), so the generous default costs nothing until written. It matters in
one direction only: `pct resize` can grow a container's rootfs in place but
cannot shrink one.

## Create the container

One command on the Proxmox host does the container, Docker, the clone and the
install. It prints its plan and creates nothing until you add `--yes` — same
convention as the homelab-monitoring scripts.

```bash
git clone https://github.com/eiyanproject/recipe-catalog /srv/cookcatalog-src
cd /srv/cookcatalog-src/scripts

./bootstrap-lxc.sh --ctid 115 --hostname cookcatalog   --ip 192.168.0.43/24 --gw 192.168.0.1          # plan only
./bootstrap-lxc.sh --ctid 115 --hostname cookcatalog   --ip 192.168.0.43/24 --gw 192.168.0.1 --yes    # apply
```

Defaults: 2 cores, 2048 MB RAM, 512 MB swap, 16 GB on `local-lvm`, unprivileged
with `nesting=1,keyctl=1`, `onboot=1`. Override any of them with `--cores`,
`--memory`, `--disk`, `--storage`, `--bridge`, `--port`.

It refuses a CTID already used **anywhere in the cluster** (not just on this
node — `pct status` only sees local guests, so a plain check would let
`pct create` fail confusingly later), and refuses to start if the target
storage has less free space than `--disk`.

`--slim` drops review prose on a small container. `--no-ingest` brings the
stack up empty, so you can ingest later at a quieter time.

Budget **about 90 minutes unattended** for a first run — ~63 min corpus ingest
plus ~25 min USDA enrichment. The container is busy throughout.

Doing it by hand instead:

```bash
pct create 115 local:vztmpl/debian-13-standard_13.0-1_amd64.tar.zst   --hostname cookcatalog --cores 2 --memory 2048 --swap 512   --rootfs local-lvm:16 --unprivileged 1   --features nesting=1,keyctl=1   --net0 name=eth0,bridge=vmbr0,ip=192.168.0.43/24,gw=192.168.0.1   --onboot 1
pct start 115
```

Then install Docker inside it and run `./scripts/install.sh`.

## Updating

From the Proxmox host, with an optional rollback point:

```bash
./update-lxc.sh --ctid 115 --snapshot --yes
```

It ends with the after-update check, `scripts/smoke.sh <url>` (read-only:
`/api/health` and its `version`, the main page, a real search). On a failure it
names the check and prints the rollback command; it never rolls back by itself.
CI runs the same check against a fresh build (`scripts/ci-smoke.sh`), and
homelab's update playbook runs it after each update.

Or inside the container:

```bash
./scripts/update.sh              # pull, rebuild, re-apply migrations, restart
./scripts/update.sh --tokens     # + rebuild the pantry word index (~4 min)
./scripts/update.sh --enrich     # + re-run USDA matching (~25 min)
./scripts/update.sh --no-pull    # rebuild the working tree as-is
```

The corpus is never touched by `update.sh`. Migrations are
`CREATE ... IF NOT EXISTS`, so re-applying them is a no-op on a current schema
and picks up anything new. It refuses to pull over a dirty working tree.

## OS updates and dependencies

- **Debian security patches** install on their own: `bootstrap-lxc.sh` sets up
  `unattended-upgrades` (security origin only, no automatic reboot). A CT built
  before this change needs it once: `pct exec 115 -- bash -c 'apt-get install -y
  unattended-upgrades && printf "APT::Periodic::Update-Package-Lists \"1\";\nAPT::Periodic::Unattended-Upgrade \"1\";\n"
  > /etc/apt/apt.conf.d/20auto-upgrades'`.
- **Monthly, by hand:** `pct exec 115 -- apt-get update && apt-get -s dist-upgrade`
  to see what is held back (Docker, the kernel is the host's), then
  `./update-lxc.sh --ctid 115 --snapshot --yes`. Reboot the CT if
  `/var/run/reboot-required` exists.
- **Images and packages** are pinned (tag and digest in `Dockerfile` and the
  compose files, ranges plus `web/package-lock.json` for libraries).
  Dependabot opens a weekly PR per ecosystem; CI must pass, then merge and
  deploy with `update-lxc.sh`. Postgres major and Python minor bumps are
  ignored on purpose: a Postgres major needs a dump and restore (see Backup).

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
