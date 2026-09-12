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
- **USDA nutrition enrichment** for the ingredient vocabulary.
- **License-aware querying** — one flag switches between "everything" and
  "only sources that permit commercial reuse".

## Quick start

```bash
docker compose up -d db
./scripts/download.sh foodcom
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

For the LXC deployment see [DEPLOY-LXC.md](DEPLOY-LXC.md).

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
