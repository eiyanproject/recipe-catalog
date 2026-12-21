# ingest/

Turns raw datasets into rows in Postgres.

| Path | Purpose |
|---|---|
| `adapters/base.py` | The common recipe format every source is converted into |
| `adapters/foodcom.py` | Food.com: 231k recipes with reviews and nutrition |
| `adapters/themealdb.py` | TheMealDB: 793 recipes with quantities and images |
| `ingredient_parser.py` | `"2 tbsp chopped parsley"` → amount, unit, ingredient |
| `build_tokens.py` | Builds the word index behind pantry search |
| `load.py` | Streaming bulk loader (Postgres `COPY`) |
| `enrich_nutrition.py` | Matches ingredients to USDA nutrition data |
| `migrations/` | SQL schema: tables, search indexes, enrichment, pantry tokens |

Every row keeps the id of its source, and every source keeps its license.
