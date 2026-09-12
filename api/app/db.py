from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import get_settings

_pool: ConnectionPool | None = None


def init_pool() -> ConnectionPool:
    global _pool
    s = get_settings()
    if _pool is None:
        _pool = ConnectionPool(
            s.database_url,
            min_size=s.pool_min,
            max_size=s.pool_max,
            kwargs={"row_factory": dict_row},
            open=True,
        )
    return _pool


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def cursor():
    pool = init_pool()
    with pool.connection() as conn, conn.cursor() as cur:
        yield cur
