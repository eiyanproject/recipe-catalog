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
    with cursor() as cur:
        cur.execute("SELECT count(*) AS n FROM recipe")
        n = cur.fetchone()["n"]
    return {"status": "ok", "recipes": n, "public_only": settings.public_only}


# The built React bundle is served by this same process in production, so the
# LXC runs two containers (db + app) instead of three.
_static = Path(settings.static_dir)
if _static.is_dir():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        target = _static / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(_static / "index.html")
