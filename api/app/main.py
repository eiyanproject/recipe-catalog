from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .db import close_pool, cursor, init_pool
from .routers import facets, pantry, recipes, search


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pool()
    yield
    close_pool()


app = FastAPI(
    title="Recipe Catalog API",
    version="0.1.0",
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
    return {"status": "ok", "recipes_approx": n, "public_only": settings.public_only}


# The built React bundle is served by this same process in production, so the
# LXC runs two containers (db + app) instead of three.
def _safe_static_file(root: Path, rel: str) -> Path | None:
    """The file at root/rel, only if it resolves to somewhere inside root.

    Resolving first collapses ".." segments and follows symlinks, so neither
    can lead out of the static dir.
    """
    if not rel or "\x00" in rel:
        return None
    base = root.resolve()
    target = (base / rel).resolve()
    if target.is_file() and target.is_relative_to(base):
        return target
    return None


_static = Path(settings.static_dir)
if _static.is_dir():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        target = _safe_static_file(_static, full_path)
        if target is not None:
            return FileResponse(target)
        return FileResponse(_static / "index.html")
