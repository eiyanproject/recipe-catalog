# Recipe Catalog - notes for Claude sessions

**Start from the code-reference notes, not the repo.** The system's Obsidian
vault (Cook Catalog) has a `Code reference` folder written from a full read of
`main`. Open `Code reference/Code reference.md` first; it links:

- Repo layout, API reference, Data shapes
- Code maps for the backend (`api/`), ingest (`ingest/`), frontend (`web/`) and scripts
- Internals: the search and pantry queries, and the bulk loader
- Dev and test recipes (build, run, test, debug, traps)

Read the repo only for the part a note points you to. Every note ends in a
**Verify this note** block; run it when your change touches what the note
describes, and fix the note (the code wins) in the same change.

Basics that are not worth a lookup:

- Read-only FastAPI + Postgres 16 + React/Vite SPA; no auth; `PUBLIC_ONLY`
  filters by `source.commercial_ok` in SQL.
- Tests: `python -m pytest -q` (12 tests: the ingredient parser and the
  version string). Web: `cd web && npm ci && npm run build`.
- Never commit `.env`, a DSN with a password, or downloaded corpora.
- `README.md` is the portfolio summary; `docs/DETAILS.md` and `DEPLOY-LXC.md`
  hold the long write-up and the deployment guide.
