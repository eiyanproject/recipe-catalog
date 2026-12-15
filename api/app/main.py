from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import APP_VERSION, build_version, get_settings
from .db import close_pool, cursor, init_pool
from .routers import facets, pantry, recipes, search


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(
    title="Recipe Catalog API",
    version=APP_VERSION,
    description="Search over locally-ingested open recipe datasets.",
    lifespan=lifespan,
)

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(search.router, prefix="/api", tags=["search"])
app.include_router(recipes.router, prefix="/api", tags=["recipes"])
app.include_router(facets.router, prefix="/api", tags=["facets"])
app.include_router(pantry.router, prefix="/api", tags=["pantry"])


@app.get("/api/health", tags=["meta"])
def health() -> dict:
    # Planner estimate, not count(*). The Docker HEALTHCHECK hits this every
    # 30s and an exact count is a full scan of 231k rows for a number nobody
    # needs to be exact. Falls back to a real count only on an empty/unanalyzed
    # table, where the scan is free anyway.
    with cursor() as cur:
        cur.execute(
            "SELECT reltuples::bigint AS n FROM pg_class WHERE relname = 'recipe'"
        )
        row = cur.fetchone()
        n = int(row["n"]) if row and row["n"] and row["n"] > 0 else None
        if n is None:
            cur.execute("SELECT count(*) AS n FROM recipe")
            n = cur.fetchone()["n"]
    # Named _approx because reltuples drifts between ANALYZEs -- it read
    # 189,660 against 231,636 actual rows. The exact figure the UI shows
    # comes from /api/facets.total_recipes, which is cached.
    return {
        "status": "ok",
        "version": build_version(),
        "recipes_approx": n,
        "public_only": settings.public_only,
    }


# The built React bundle is served by this same process in production, so the
# LXC runs two containers (db + app) instead of three.
_static = Path(settings.static_dir)
if _static.is_dir():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        # An unknown API path is an error, not the SPA: a typo or a removed
        # endpoint must not look like success.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        target = _static / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(_static / "index.html")
