#!/usr/bin/env bash
# Creates the cookcatalog LXC on a Proxmox node, installs Docker inside it,
# clones this repo and runs the full install.
#
# RUN THIS ON THE PROXMOX HOST (not inside a container).
#
#   ./bootstrap-lxc.sh --ctid 115 --hostname cookcatalog \
#       --ip 192.168.0.43/24 --gw 192.168.0.1
#
# Nothing is created until you pass --yes. Without it you get the plan only.
set -euo pipefail

CTID=""; HOSTNAME_="cookcatalog"; IP=""; GW=""
STORAGE="local-lvm"; DISK="16"; MEMORY="2048"; SWAP="512"; CORES="2"; BRIDGE="vmbr0"
REPO="https://github.com/eiyanproject/recipe-catalog.git"
APP_PORT="8000"
CONFIRM="no"; SLIM="no"; INGEST="yes"

die() { echo "error: $*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ctid)      CTID="$2"; shift 2 ;;
    --hostname)  HOSTNAME_="$2"; shift 2 ;;
    --ip)        IP="$2"; shift 2 ;;
    --gw)        GW="$2"; shift 2 ;;
    --storage)   STORAGE="$2"; shift 2 ;;
    --disk)      DISK="$2"; shift 2 ;;
    --memory)    MEMORY="$2"; shift 2 ;;
    --swap)      SWAP="$2"; shift 2 ;;
    --cores)     CORES="$2"; shift 2 ;;
    --bridge)    BRIDGE="$2"; shift 2 ;;
    --repo)      REPO="$2"; shift 2 ;;
    --port)      APP_PORT="$2"; shift 2 ;;
    --slim)      SLIM="yes"; shift ;;
    --no-ingest) INGEST="no"; shift ;;
    --yes)       CONFIRM="yes"; shift ;;
    -h|--help)   sed -n '2,10p' "$0"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v pct >/dev/null || die "pct not found - run this on the Proxmox host"
[[ -n "$CTID" ]] || die "--ctid is required (pvesh get /cluster/nextid suggests one)"
[[ -n "$IP"   ]] || die "--ip is required (CIDR, e.g. 192.168.0.43/24)"
[[ -n "$GW"   ]] || die "--gw is required"

# VMIDs are unique across the whole CLUSTER, not per node. `pct status` only
# knows about guests on this host, so on a cluster it would happily accept an
# ID already used on the other node, and pct create then fails confusingly.
if pvesh get /cluster/resources --type vm --output-format json 2>/dev/null \
     | grep -qE "\"vmid\":\s*${CTID}[,}]"; then
  suggested=$(pvesh get /cluster/nextid 2>/dev/null || true)
  die "CTID $CTID is already in use somewhere in this cluster${suggested:+ - next free id is $suggested}"
fi
pct status "$CTID" &>/dev/null && die "CTID $CTID already exists on this node - pick another"

# Refuse early rather than half-way through a 90-minute ingest.
AVAIL_GB=$(pvesm status --storage "$STORAGE" 2>/dev/null | awk 'NR==2 {printf "%d", $5/1024/1024}' || echo 0)
if [[ "$AVAIL_GB" -gt 0 && "$AVAIL_GB" -lt "$DISK" ]]; then
  die "$STORAGE has ${AVAIL_GB} GB free, need ${DISK} GB"
fi

TEMPLATE=$(pveam list local 2>/dev/null | awk '/debian-1[0-9]-standard/ {print $1}' | sort -V | tail -1 || true)
if [[ -z "$TEMPLATE" ]]; then
  echo "No Debian template found locally. Available to download:"
  pveam available --section system | grep debian | tail -5
  die "run: pveam update && pveam download local <template-name>, then re-run"
fi

LOCAL_IP="${IP%%/*}"

cat <<PLAN

  Plan
  ----
  node          $(hostname)
  container     $CTID  ($HOSTNAME_)
  resources     ${CORES} cores, ${MEMORY} MB RAM, ${SWAP} MB swap, ${DISK} GB on ${STORAGE}
  storage free  ${AVAIL_GB:-?} GB on ${STORAGE}
  network       ${IP} via ${GW} on ${BRIDGE}
  features      nesting=1,keyctl=1  (required for Docker in an unprivileged LXC)
  template      ${TEMPLATE}
  repo          ${REPO}
  app           http://${LOCAL_IP}:${APP_PORT}
  ingest        ${INGEST}$( [[ "$SLIM" == "yes" ]] && echo "  (--slim: review prose dropped, ~500 MB smaller)" )

  The ingest downloads 280 MB and then works for about 90 minutes
  (~63 min corpus + ~25 min USDA nutrition). The container is busy throughout.

PLAN

if [[ "$CONFIRM" != "yes" ]]; then
  echo "  Dry run. Nothing was created. Re-run with --yes to apply."
  exit 0
fi

echo "==> creating container $CTID"
pct create "$CTID" "$TEMPLATE" \
  --hostname "$HOSTNAME_" \
  --cores "$CORES" --memory "$MEMORY" --swap "$SWAP" \
  --rootfs "${STORAGE}:${DISK}" \
  --net0 "name=eth0,bridge=${BRIDGE},ip=${IP},gw=${GW}" \
  --features nesting=1,keyctl=1 \
  --unprivileged 1 --onboot 1

echo "==> starting"
pct start "$CTID"

echo "==> waiting for network"
for _ in $(seq 1 30); do
  pct exec "$CTID" -- getent hosts github.com &>/dev/null && break
  sleep 2
done

echo "==> installing prerequisites"
pct exec "$CTID" -- bash -lc '
  set -e
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq ca-certificates curl git unzip rsyslog unattended-upgrades >/dev/null
  # Debian security updates only (the package default). Docker comes from its
  # own repo and is not in that origin list, so the engine never restarts
  # under the app; it is updated by hand (DEPLOY-LXC.md "OS updates").
  printf "APT::Periodic::Update-Package-Lists \"1\";\nAPT::Periodic::Unattended-Upgrade \"1\";\n" \
    > /etc/apt/apt.conf.d/20auto-upgrades
'

echo "==> installing Docker"
pct exec "$CTID" -- bash -lc 'curl -fsSL https://get.docker.com | sh' >/dev/null

echo "==> cloning repo"
pct exec "$CTID" -- bash -lc "
  set -e
  rm -rf /srv/cookcatalog
  git clone --depth 1 '${REPO}' /srv/cookcatalog
"

# APP_PORT has to be in .env before install.sh reads it; install.sh generates
# the rest of the file (including a random POSTGRES_PASSWORD) if it is absent,
# so seed only what differs from the defaults.
echo "==> seeding .env"
pct exec "$CTID" -- bash -lc "
  set -e
  cd /srv/cookcatalog
  cp .env.example .env
  PW=\$(head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 24)
  sed -e \"s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=\${PW}|\" \
      -e \"s|^APP_PORT=.*|APP_PORT=${APP_PORT}|\" .env > .env.tmp
  mv .env.tmp .env
  chmod 600 .env
"

# --no-ingest is handled here, not by install.sh: it has no such flag, and the
# distinction is "bring the stack up empty" vs "run the whole install".
ARGS=""
[[ "$SLIM" == "yes" ]] && ARGS="--slim"

if [[ "$INGEST" == "no" ]]; then
  echo "==> building and starting (no ingest; the catalog will be empty)"
  pct exec "$CTID" -- bash -lc '
    cd /srv/cookcatalog
    docker compose -f docker-compose.prod.yml up -d --build
  '
else
  echo "==> running install (this is the ~90 minute part)"
  pct exec "$CTID" -- bash -lc "cd /srv/cookcatalog && bash ./scripts/install.sh ${ARGS}"
fi

cat <<DONE

  Done.

  App            http://${LOCAL_IP}:${APP_PORT}
  Health         http://${LOCAL_IP}:${APP_PORT}/api/health
  Postgres pw    pct exec ${CTID} -- grep POSTGRES_PASSWORD /srv/cookcatalog/.env

  Update later, from this host:

    ./update-lxc.sh --ctid ${CTID}

  Wire it into monitoring (run on THIS host, from the monitoring repo):

    ./gen-targets.sh --ctid ${CTID}
    ./setup-guest-logging.sh --collector <mon-lxc-ip> --yes

  NOTE: the Food.com corpus states no licence, so this instance is for the
  homelab only. .env ships PUBLIC_ONLY=false to match. Set it to true before
  putting it behind a tunnel, and be aware the catalog then returns nothing
  until a cleanly-licensed source is ingested.

DONE
