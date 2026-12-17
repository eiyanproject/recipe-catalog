# Dependency audit log

One line per run. Re-run before a release (TS-SEC-03).

| Date | Tool | Scope | Result |
|---|---|---|---|
| 2026-12-17 | `npm audit` (run in `web/`) | `web/package-lock.json` | 0 vulnerabilities |
| 2026-12-17 | `pip-audit -r api/requirements.txt` | API dependencies | No known vulnerabilities |

Not in this repository (the RCP-9 checklist covers other repos, to be recorded there):
`govulncheck` (learnbox, kakeibo), `npm audit` (vnc-gateway, learnbox web, catalog-ui,
web-video-editor ui), `cargo audit` (catalog-api, web-video-editor api), and the
kakeibo `/login` rate limit.
