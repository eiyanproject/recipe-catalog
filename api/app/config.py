import os
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://recipes:recipes@localhost:5433/recipes"
    # PUBLIC_ONLY=true restricts every query to sources with commercial_ok,
    # which is how the same image serves a private homelab instance and a
    # public one without a second build.
    public_only: bool = False
    pool_min: int = 1
    pool_max: int = 5
    max_offset: int = 10000
    static_dir: str = "static"
    cors_origins: str = "http://localhost:5173"

    class Config:
        env_file = ".env"


APP_VERSION = "0.1.0"


def build_version() -> str:
    """APP_VERSION plus the commit the image was built from (GIT_COMMIT, a
    build argument set by scripts/install.sh and update.sh), as /api/health
    reports it."""
    commit = os.environ.get("GIT_COMMIT", "").strip() or "unknown"
    return f"{APP_VERSION}+{commit}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
