# Recipe Catalog

A self-hosted search engine over **231,636 open recipes**. Postgres + FastAPI +
React, sized to run in a 2 GB container. No account is needed for any
dataset: everything is downloaded anonymously and lives in my own database.
Built with Claude Code.

## What it does

- **Full-text search** with weighted ranking (title > tags > ingredients >
  description) plus fuzzy title matching.
- **Pantry search:** enter what you have, get recipes ranked by how few extra
  items you'd need to buy.
- **Filters** by cuisine, course, diet and cooking time.
- **Nutrition** per recipe, enriched from the USDA food database.
- **License-aware:** one switch limits results to sources that allow
  commercial reuse.
- Dark and light themes.

Typical warm response times: recipe detail ~30 ms, a 570-match search
~140 ms, measured on the 2 GB profile.

```
 datasets ─▶ ingest/ adapters ─▶ one common schema ─▶ bulk load ─▶ PostgreSQL
                                                                     │
                                     React SPA ◀── FastAPI (read-only)
```

Adding a new dataset is one new adapter file; the schema, loader and API
don't change.

**Stack:** Python · FastAPI · PostgreSQL (full-text + trigram search) · React ·
TypeScript · Vite · Docker Compose · GitHub Actions

## Repository layout

| Folder | What's in it |
|---|---|
| [`ingest/`](ingest/) | Download → parse → load pipeline, dataset adapters, SQL migrations |
| [`api/`](api/) | The FastAPI back end |
| [`web/`](web/) | The React front end |
| [`scripts/`](scripts/) | Install, update, download and smoke-test scripts |
| [`tests/`](tests/) | pytest tests |
| [`design/`](design/) | UI design mock-ups |
| [`data/`](data/) | Where downloaded datasets go (not committed) |
| [`docs/`](docs/) | The full technical write-up |
| `DEPLOY-LXC.md` | Deploying on a small Proxmox container |
| `Dockerfile`, `docker-compose*.yml` | Dev and production stacks |

Full technical details: [docs/DETAILS.md](docs/DETAILS.md).
