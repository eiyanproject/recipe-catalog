#!/usr/bin/env bash
# Updates the cookcatalog LXC from the Proxmox host: optional snapshot, then
# runs the in-container update (pull, rebuild, migrate, restart).
#
# RUN THIS ON THE PROXMOX HOST.
#
#   ./update-lxc.sh --ctid 115
#   ./update-lxc.sh --ctid 115 --snapshot        # rollback point first
#   ./update-lxc.sh --ctid 115 --tokens --enrich # also rebuild derived data
#
# Nothing is changed until you pass --yes. Without it you get the plan only.
set -euo pipefail

CTID=""; DIR="/srv/cookcatalog"
SNAPSHOT="no"; TOKENS="no"; ENRICH="no"; CONFIRM="no"

die() { echo "error: $*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --ctid)     CTID="$2"; shift 2 ;;
    --dir)      DIR="$2"; shift 2 ;;
    --snapshot) SNAPSHOT="yes"; shift ;;
    --tokens)   TOKENS="yes"; shift ;;
    --enrich)   ENRICH="yes"; shift ;;
    --yes)      CONFIRM="yes"; shift ;;
    -h|--help)  sed -n '2,11p' "$0"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

command -v pct >/dev/null || die "pct not found - run this on the Proxmox host"
[[ -n "$CTID" ]] || die "--ctid is required"
pct status "$CTID" &>/dev/null || die "CTID $CTID does not exist on this node"
[[ "$(pct status "$CTID")" == "status: running" ]] || die "CTID $CTID is not running"
pct exec "$CTID" -- test -d "$DIR/.git" \
  || die "$DIR is not a git checkout inside CT $CTID (use --dir)"

CURRENT=$(pct exec "$CTID" -- bash -lc "cd '$DIR' && git rev-parse --short HEAD" 2>/dev/null || echo "?")
BRANCH=$(pct exec "$CTID" -- bash -lc "cd '$DIR' && git rev-parse --abbrev-ref HEAD" 2>/dev/null || echo "?")

EXTRA=""
[[ "$TOKENS" == "yes" ]] && EXTRA="$EXTRA --tokens"
[[ "$ENRICH" == "yes" ]] && EXTRA="$EXTRA --enrich"

cat <<PLAN

  Plan
  ----
  node          $(hostname)
  container     $CTID  ($(pct config "$CTID" | awk '/^hostname:/ {print $2}'))
  checkout      $DIR  @ ${BRANCH} ${CURRENT}
  snapshot      ${SNAPSHOT}
  extra work    ${EXTRA:- none}$( [[ "$ENRICH" == "yes" ]] && echo "   (--enrich adds ~25 min)" )

  The corpus is never re-ingested by this script. Migrations are
  CREATE ... IF NOT EXISTS, so re-applying them is a no-op on a current schema.

PLAN

if [[ "$CONFIRM" != "yes" ]]; then
  echo "  Dry run. Nothing was changed. Re-run with --yes to apply."
  exit 0
fi

if [[ "$SNAPSHOT" == "yes" ]]; then
  SNAP="preupdate-$(date +%Y%m%d-%H%M)"
  echo "==> snapshotting as $SNAP"
  # A thin-LVM snapshot of a 16 GB rootfs is cheap, but it is NOT a backup:
  # it lives on the same disk as the container.
  pct snapshot "$CTID" "$SNAP" --description "before cookcatalog update from ${CURRENT}"
  echo "    roll back with: pct rollback $CTID $SNAP"
fi

echo "==> running the in-container update"
pct exec "$CTID" -- bash -lc "cd '$DIR' && bash ./scripts/update.sh${EXTRA}"

NEW=$(pct exec "$CTID" -- bash -lc "cd '$DIR' && git rev-parse --short HEAD" 2>/dev/null || echo "?")

echo "==> after-update check"
# The container's checkout is the version just installed, so its smoke.sh is
# the matching one. It never rolls back by itself.
if ! pct exec "$CTID" -- bash -lc "cd '$DIR' && bash ./scripts/smoke.sh http://127.0.0.1:\$(grep -oP '^APP_PORT=\K.*' .env || echo 8000)"; then
  echo
  echo "  error: the after-update check failed (the FAIL line above). The update is in place (${CURRENT} -> ${NEW})." >&2
  if [[ "$SNAPSHOT" == "yes" ]]; then
    echo "  To go back: pct rollback $CTID $SNAP" >&2
  else
    echo "  There is no snapshot from this run (it was started without --snapshot)." >&2
  fi
  exit 1
fi

cat <<DONE

  Done.  ${CURRENT} -> ${NEW}

  Health   pct exec ${CTID} -- curl -s localhost:\$(grep -oP '^APP_PORT=\K.*' ${DIR}/.env)/api/health
  Logs     pct exec ${CTID} -- docker compose -f ${DIR}/docker-compose.prod.yml logs -f app

DONE
