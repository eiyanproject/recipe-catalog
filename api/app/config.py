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


@lru_cache
def get_settings() -> Settings:
    return Settings()
