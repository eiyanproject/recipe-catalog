# scripts/

| Script | Purpose |
|---|---|
| `download.sh` | Fetch the datasets into `data/raw/` |
| `bootstrap.sh` | Download, migrate and load everything from scratch |
| `bootstrap-lxc.sh` | Create the Proxmox container and run the above |
| `install.sh`, `update.sh`, `update-lxc.sh` | Install and update on the container |
| `smoke.sh`, `smoke.py`, `ci-smoke.sh` | Health checks after install/update and in CI |
