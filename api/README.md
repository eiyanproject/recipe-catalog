# api/

The read-only FastAPI back end (`app/`).

| Path | Purpose |
|---|---|
| `main.py` | App setup, health check, serving the built front end |
| `config.py`, `db.py` | Settings and the database connection pool |
| `schemas.py` | Response models |
| `routers/search.py` | Weighted full-text search with filters |
| `routers/recipes.py` | Recipe detail and similar recipes by ingredient |
| `routers/pantry.py` | Pantry search: recipes by what you already have |
| `routers/facets.py` | Cached counts for the filter sidebar |
