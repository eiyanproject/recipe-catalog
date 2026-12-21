<!-- Full technical write-up. The short overview is the repo's README.md. -->

# Recipe Catalog

A locally-hosted search UI over open recipe datasets. Postgres + FastAPI +
React, packaged to run on a small LXC.

Nothing here needs an account. Every dataset is fetched anonymously over plain
HTTP, and the whole corpus lives in your own Postgres.

## What's in the box

- **231,636 recipes** from Food.com, with 2.1M ingredient rows, 1.13M reviews
  and per-recipe nutrition.
- **Full-text search** with weighted ranking (title > tags > ingredients >
  description) plus trigram fuzzy title matching.
- **Pantry search** — enter what you have, get recipes ranked by how few extra
  items you'd need to buy.
- **Faceted filtering** by cuisine, course, diet tags and cooking time.
- **USDA nutrition enrichment** for the ingredient vocabulary (26% of names
  matched; see Measured performance).
- **License-aware querying** — one flag switches between "everything" and
  "only sources that permit commercial reuse".
- **Dark and light themes** — a "culinary data terminal" palette; the choice
  persists per browser and follows the OS until you override it.

## Install

On a Proxmox host, one command builds the container and everything in it:

```bash
./scripts/bootstrap-lxc.sh --ctid 115 --hostname cookcatalog   --ip 192.168.0.43/24 --gw 192.168.0.1 --yes
```

It prints its plan and creates nothing without `--yes`. Update it later from
the host with `./scripts/update-lxc.sh --ctid 115 --snapshot --yes`.

On any other Docker host:

```bash
git clone https://github.com/eiyanproject/recipe-catalog /opt/recipe-catalog
cd /opt/recipe-catalog
./scripts/install.sh
```

It checks prerequisites, generates a password, builds, downloads the corpus,
ingests, enriches and starts the stack. Re-running it is safe — it skips the
ingest when the database already holds recipes. Add `--slim` on a 1 GB box to
drop review prose.

To update later:

```bash
./scripts/update.sh              # pull, rebuild, migrate, restart
./scripts/update.sh --tokens     # also rebuild the pantry word index
./scripts/update.sh --enrich     # also re-run USDA matching
```

## Developing

```bash
docker compose up -d db
./scripts/download.sh all
python ingest/load.py --source foodcom --root data/raw
python ingest/enrich_nutrition.py
uvicorn app.main:app --app-dir api --reload
```

Frontend in a second terminal:

```bash
cd web && npm install && npm run dev
```

The dev server proxies `/api` to port 8000, so the app uses same-origin paths
in both dev and production.

For the LXC deployment see [DEPLOY-LXC.md](../DEPLOY-LXC.md).

## Data sources surveyed

The research behind the dataset choice, since access and license are separate
questions and both matter.

| Source | Account | Download | License | Verdict |
|---|---|---|---|---|
| [Food.com](https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions) | No | 280 MB zip | Unspecified by uploader | **Chosen.** Only corpus with ratings/reviews |
| [RecipeNLG](https://www.kaggle.com/datasets/paultimothymooney/recipenlg) | No | 674 MB zip | Research/non-commercial only | 2.2M rows, too heavy for a small LXC |
| [Wikibooks Cookbook](https://huggingface.co/datasets/gossminn/wikibooks-cookbook) | No | small JSON | **CC BY-SA 4.0** | The clean-license option for public deploys |
| [TheMealDB](https://www.themealdb.com/api.php) | No | API only | Free tier is dev-only | 793 recipes; adapter included |
| [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets) | No (bulk) | 6 MB zip | Public domain | Used for nutrition enrichment |
| [Open Food Facts](https://world.openfoodfacts.org/data) | No | 1.28 GB CSV | ODbL | Packaged products, not recipes |

Kaggle serves public datasets unauthenticated through its `api/v1` path. The
website UI still requires a login, so use the direct URL.

## Architecture

```
ingest/                      adapters -> canonical schema -> COPY -> Postgres
  adapters/base.py           CanonicalRecipe contract
  adapters/foodcom.py        231k recipes, no quantities, has nutrition
  adapters/themealdb.py      793 recipes, has quantities and images
  ingredient_parser.py       "2 tbsp chopped parsley" -> (2, tbsp, parsley)
  build_tokens.py            word index that powers pantry search
  load.py                    streaming bulk loader
  enrich_nutrition.py        USDA trigram matching
api/app/                     FastAPI, read-only
  routers/search.py          weighted FTS + facet filters
  routers/recipes.py         detail, similar-by-ingredient
  routers/pantry.py          inverse search
  routers/facets.py          cached sidebar counts
web/src/                     React + Vite SPA
```

**The dataset is a plugin, not an assumption.** Adding a source is a new file
in `ingest/adapters/` plus a row in the `ADAPTERS` dict — the schema, loader
and API never change. Every row carries its `source_id`, and every source
carries its license.

## Measured performance

Full pipeline run on Docker Desktop / Windows, Postgres tuned to the 2 GB LXC
profile. Warm timings, 24 results per page:

| Endpoint | Time |
|---|---|
| `/api/health` | 13 ms |
| `/api/facets` (cached) | 6 ms |
| `/api/recipes/{id}` | 30 ms |
| `/api/search?q=thai curry` (570 matches) | 136 ms |
| `/api/search?q=chicken` (41,702 matches) | 770 ms-1.0 s |
| `/api/search` no query (default landing view) | 160 ms |
| `/api/pantry` (3-4 terms) | 0.5-1.7 s |
| `/api/recipes/{id}/similar` | ~2.7 s (known slow, see below) |

Build and load costs:

| Step | Time | Result |
|---|---|---|
| Download Food.com | 11 s | 280 MB |
| Full ingest | **63 min** | 1,782 MB database |
| Pantry token index | 3.5 min | 3.5M tokens |
| USDA enrichment | 27 min | 3,424 of 13,012 names matched |
| Docker image build | 31 s | 273 MB image |
| App container at rest | - | **59 MB RSS** |

Two things worth knowing before you tune anything:

- **Relevance search approximates on broad queries.** `ts_rank_cd` over 41,702
  fat tsvectors costs ~3.6 s of a 4 s request, while the index scan is 250 ms.
  So relevance sorting ranks only the 2,000 most-reviewed matches
  (`RANK_POOL` in `search.py`), which cut that to 245 ms. Queries matching
  fewer than 2,000 recipes are unaffected and remain exact; the response sets
  `truncated: true` when the approximation applied.
- **Pantry search uses a word index, not substring matching.** Matching
  `name_normalized LIKE '%term%'` over 2.1M ingredient rows cost ~3.0 s in the
  aggregation stage alone; the `ingredient_token` table (migration 004) does
  the same work in **358 ms** via an index-only scan.
- **`/similar` is the slowest endpoint** at ~2.7 s and is not yet optimised. It
  joins the 2.1M-row ingredient table both ways. A materialised
  ingredient-overlap table would fix it if it matters.
- **Cold-cache first hits are much slower** than the warm numbers above -- a
  first pantry query after an idle period measured 19 s here, against a 1.8 GB
  database with `shared_buffers=256MB`. On a small LXC, budget for this or
  raise `PG_SHARED_BUFFERS`.

## Known limitations of this corpus

Discovered by inspecting the real data, not the dataset description:

- **No quantities or units.** Food.com's `ingredients` column is pre-cleaned to
  bare names. Recipe scaling is therefore impossible from this source. The
  parser and schema support amounts because other adapters supply them.
- **No images.** The UI is typography-led as a result.
- **`minutes` contains int32 sentinels** (2147483647) and zeros. Clamped to a
  one-week ceiling at ingest; roughly 1,100 rows have no usable time.
- **Nutrition is percent-daily-value**, not grams, for everything except
  calories. The UI labels it accordingly.
- **Ingredient normalisation is lossy.** `tomatoes` → `tomatoe`. Wrong as
  English, but consistent, which is all a join key needs.

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/search` | `q`, `tags[]`, `max_minutes`, `min_rating`, `max_ingredients`, `source`, `sort`, `limit`, `offset` |
| `GET /api/recipes/{id}` | Full detail with ingredients, steps, nutrition, reviews |
| `GET /api/recipes/{id}/similar` | Ranked by shared ingredients |
| `GET /api/pantry` | `have[]`, `max_missing`, `min_matched`, `max_minutes` |
| `GET /api/facets` | Sidebar counts, cached in-process |
| `GET /api/health` | Recipe count and mode |

Interactive docs at `/docs`.

## Licensing

The Food.com upload states no license, so `commercial_ok` is `false` and
`PUBLIC_ONLY=true` excludes it from every query. Ingest a cleanly-licensed
source before putting an instance on the public internet.
