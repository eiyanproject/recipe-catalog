"""Build the pantry token index from the ingredient table.

Runs standalone so an existing database can gain the index without a full
re-ingest; load.py also calls it at the end of a fresh load.

    python ingest/build_tokens.py
"""

from __future__ import annotations

import argparse
import os
import time

import psycopg

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")

# Words that carry no selectivity as a pantry term.
STOPWORDS = (
    "and",
    "or",
    "the",
    "a",
    "of",
    "for",
    "with",
    "to",
    "in",
    "fresh",
    "dried",
    "ground",
    "large",
    "small",
    "medium",
)


def build(conn: psycopg.Connection) -> int:
    with conn.cursor() as cur:
        with open(
            os.path.join(MIGRATIONS, "004_pantry_tokens.sql"), encoding="utf-8"
        ) as fh:
            cur.execute(fh.read())
        conn.commit()

        cur.execute("SET LOCAL work_mem = '128MB'")
        cur.execute("TRUNCATE ingredient_token")
        cur.execute(
            """
            INSERT INTO ingredient_token (ingredient_id, recipe_id, token)
            SELECT i.id, i.recipe_id, w.token
            FROM ingredient i,
                 LATERAL unnest(string_to_array(i.name_normalized, ' ')) AS w(token)
            WHERE i.name_normalized IS NOT NULL
              AND length(w.token) > 2
              AND NOT (w.token = ANY(%s))
        """,
            (list(STOPWORDS),),
        )
        n = cur.rowcount
        cur.execute("ANALYZE ingredient_token")
    conn.commit()
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dsn",
        default=os.environ.get(
            "DATABASE_URL", "postgresql://recipes:recipes@localhost:5433/recipes"
        ),
    )
    args = ap.parse_args()
    t0 = time.time()
    with psycopg.connect(args.dsn) as conn:
        n = build(conn)
    print(f"built {n:,} ingredient tokens in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
