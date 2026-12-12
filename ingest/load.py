"""Bulk loader: adapter -> Postgres via COPY.

Memory strategy (this must run on a 1-2 GB LXC):
  * Never materialise the dataset. Every stage streams from the adapter
    straight into a COPY pipe.
  * The one thing held in RAM is the external_id -> recipe.id map (~231k
    entries, ~30 MB). Cheap, and it avoids a per-row round trip.
  * The recipe CSV is read twice rather than buffering 2.1M ingredient rows.
    Re-reading 294 MB of disk beats holding it all in memory.
  * Indexes are built after the load (002_search.sql), not before.

Usage:
    python ingest/load.py --source foodcom --root data/raw
    python ingest/load.py --source foodcom --root data/raw --skip-review-text
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Iterable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import psycopg
from adapters.base import BaseAdapter
from adapters.foodcom import FoodComAdapter
from adapters.themealdb import TheMealDBAdapter

ADAPTERS: dict[str, type[BaseAdapter]] = {
    "foodcom": FoodComAdapter,
    "themealdb": TheMealDBAdapter,
}

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def pg_array(items: Iterable[str]) -> str:
    """Render a Python list as a Postgres text[] literal for COPY."""
    parts = []
    for it in items:
        s = str(it).replace("\\", "\\\\").replace('"', '\\"')
        parts.append('"' + s + '"')
    return "{" + ",".join(parts) + "}"


def apply_migration(conn: psycopg.Connection, name: str) -> None:
    with open(os.path.join(MIGRATIONS, name), encoding="utf-8") as fh:
        sql = fh.read()
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()
    log("applied " + name)


def upsert_source(conn: psycopg.Connection, meta) -> int:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO source (slug, name, url, license, commercial_ok,
                                attribution_required, attribution_text, ingested_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s, now())
            ON CONFLICT (slug) DO UPDATE SET
                name=EXCLUDED.name, url=EXCLUDED.url, license=EXCLUDED.license,
                commercial_ok=EXCLUDED.commercial_ok,
                attribution_required=EXCLUDED.attribution_required,
                attribution_text=EXCLUDED.attribution_text, ingested_at=now()
            RETURNING id
            """,
            (
                meta.slug,
                meta.name,
                meta.url,
                meta.license,
                meta.commercial_ok,
                meta.attribution_required,
                meta.attribution_text,
            ),
        )
        row = cur.fetchone()
        assert row is not None  # INSERT ... RETURNING always returns a row
        return row[0]


def load_recipes(conn: psycopg.Connection, adapter: BaseAdapter, source_id: int) -> int:
    n = 0
    cols = (
        "source_id",
        "external_id",
        "title",
        "description",
        "instructions",
        "servings",
        "minutes",
        "image_url",
        "submitted",
        "n_ingredients",
        "n_steps",
    )
    stmt = "COPY recipe (" + ",".join(cols) + ") FROM STDIN"
    with conn.cursor() as cur, cur.copy(stmt) as cp:
        for r in adapter.recipes():
            cp.write_row(
                (
                    source_id,
                    r.external_id,
                    r.title,
                    r.description,
                    pg_array(r.instructions),
                    r.servings,
                    r.minutes,
                    r.image_url,
                    r.submitted,
                    len(r.ingredients),
                    len(r.instructions),
                )
            )
            n += 1
            if n % 25000 == 0:
                log("  recipes " + format(n, ","))
    conn.commit()
    return n


def id_map(conn: psycopg.Connection, source_id: int) -> dict[str, int]:
    m: dict[str, int] = {}
    with conn.cursor(name="idmap") as cur:  # server-side cursor, streamed
        cur.itersize = 50000
        cur.execute(
            "SELECT external_id, id FROM recipe WHERE source_id=%s", (source_id,)
        )
        for ext, rid in cur:
            m[ext] = rid
    return m


def _copy_stage(conn: psycopg.Connection, stmt: str, rows) -> int:
    """Run ONE COPY to completion, streaming from a generator.

    Deliberately one COPY at a time. Postgres allows a single COPY FROM STDIN
    per connection, and running three on three separate connections still
    wedges: the client interleaves writes across sockets and the last stream
    stalls short of its final rows. Sequential passes cost one extra read of
    the source CSV (~45s) and are reliable, which on an unattended ingest
    matters more than the saving.
    """
    n = 0
    with conn.cursor() as cur, cur.copy(stmt) as cp:
        for row in rows:
            cp.write_row(row)
            n += 1
    conn.commit()
    return n


def load_children(
    conn: psycopg.Connection, dsn: str, adapter: BaseAdapter, ids: dict[str, int]
) -> tuple[int, int, int]:
    """Second pass: ingredients, then tags (via staging), then nutrition."""
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS _tag_stage")
        cur.execute(
            "CREATE UNLOGGED TABLE _tag_stage (recipe_id BIGINT, tag_name TEXT)"
        )
    conn.commit()

    def ingredients():
        seen = 0
        for r in adapter.recipes():
            rid = ids.get(r.external_id)
            if rid is None:
                continue
            seen += 1
            if seen % 50000 == 0:
                log("    ..." + format(seen, ",") + " recipes")
            for pos, ing in enumerate(r.ingredients):
                yield (rid, pos, ing.raw_text, ing.qty, ing.unit, ing.name_normalized)

    def tags():
        for r in adapter.recipes():
            rid = ids.get(r.external_id)
            if rid is None:
                continue
            for t in r.tags:
                yield (rid, t)

    def nutrition():
        for r in adapter.recipes():
            rid = ids.get(r.external_id)
            if rid is None or r.nutrition is None:
                continue
            nu = r.nutrition
            yield (
                rid,
                nu.calories,
                nu.total_fat_pdv,
                nu.sugar_pdv,
                nu.sodium_pdv,
                nu.protein_pdv,
                nu.sat_fat_pdv,
                nu.carbs_pdv,
                "source",
            )

    log("  2a: ingredients")
    n_ing = _copy_stage(
        conn,
        "COPY ingredient (recipe_id,position,raw_text,qty,unit,name_normalized) FROM STDIN",
        ingredients(),
    )
    log("    " + format(n_ing, ",") + " ingredients")

    log("  2b: tags")
    n_tag = _copy_stage(conn, "COPY _tag_stage (recipe_id,tag_name) FROM STDIN", tags())
    log("    " + format(n_tag, ",") + " tag rows")

    log("  2c: nutrition")
    n_nut = _copy_stage(
        conn,
        "COPY nutrition (recipe_id,calories,total_fat_pdv,sugar_pdv,sodium_pdv,"
        "protein_pdv,sat_fat_pdv,carbs_pdv,provenance) FROM STDIN",
        nutrition(),
    )
    log("    " + format(n_nut, ",") + " nutrition rows")

    with conn.cursor() as cur:
        log("  2d: resolving tags")
        # DISTINCT over ~4.1M staged rows spills to disk at the server's normal
        # work_mem (16MB on the tuned LXC profile) and takes ~10 minutes.
        # Raising it for this one statement cuts that to well under a minute;
        # SET LOCAL scopes it to the transaction so the setting never leaks.
        cur.execute("SET LOCAL work_mem = '128MB'")
        cur.execute(
            "INSERT INTO tag (name) SELECT DISTINCT tag_name FROM _tag_stage "
            "ON CONFLICT (name) DO NOTHING"
        )
        # No ON CONFLICT: SELECT DISTINCT already guarantees uniqueness, and
        # recipe_tag carries no unique index at this point (002_search.sql adds
        # it afterwards) so there is nothing to conflict against.
        cur.execute(
            "INSERT INTO recipe_tag (recipe_id, tag_id) "
            "SELECT DISTINCT s.recipe_id, t.id FROM _tag_stage s "
            "JOIN tag t ON t.name = s.tag_name"
        )
        cur.execute("DROP TABLE _tag_stage")
    conn.commit()
    return n_ing, n_tag, n_nut


def load_reviews(
    conn: psycopg.Connection, adapter: BaseAdapter, ids: dict[str, int], with_text: bool
) -> int:
    n = 0
    stmt = "COPY review (id,recipe_id,user_id,rating,review,date) FROM STDIN"
    with conn.cursor() as cur, cur.copy(stmt) as cp:
        for seq, ext, user_id, rating, text, dt in adapter.reviews():
            recipe_id = ids.get(str(ext))
            if recipe_id is None:
                continue  # orphan interaction; the dataset has many
            cp.write_row(
                (seq, recipe_id, user_id, rating, text if with_text else None, dt)
            )
            n += 1
            if n % 100000 == 0:
                log("  reviews " + format(n, ","))
    conn.commit()
    return n


def finalize(conn: psycopg.Connection, source_id: int) -> None:
    with conn.cursor() as cur:
        log("rolling up ratings")
        cur.execute("""
            UPDATE recipe r SET avg_rating = s.avg_r, review_count = s.n
            FROM (SELECT recipe_id, avg(rating)::real AS avg_r, count(*) AS n
                  FROM review WHERE rating IS NOT NULL GROUP BY recipe_id) s
            WHERE r.id = s.recipe_id
        """)
        conn.commit()

        log("building weighted search_doc")
        cur.execute(
            """
            WITH g AS (
                SELECT rt.recipe_id, string_agg(replace(t.name,'-',' '), ' ') AS tags
                FROM recipe_tag rt JOIN tag t ON t.id = rt.tag_id
                GROUP BY rt.recipe_id
            ), i AS (
                SELECT recipe_id, string_agg(name_normalized, ' ') AS ings
                FROM ingredient GROUP BY recipe_id
            )
            UPDATE recipe r SET search_doc =
                setweight(to_tsvector('english', coalesce(r.title,'')), 'A') ||
                setweight(to_tsvector('english', coalesce(g.tags,'')), 'B') ||
                setweight(to_tsvector('english', coalesce(i.ings,'')), 'C') ||
                setweight(to_tsvector('english', left(coalesce(r.description,''),4000)), 'D')
            FROM g FULL JOIN i USING (recipe_id)
            WHERE r.id = coalesce(g.recipe_id, i.recipe_id) AND r.source_id = %s
        """,
            (source_id,),
        )
        conn.commit()

        log("ANALYZE")
        cur.execute("ANALYZE recipe")
        cur.execute("ANALYZE ingredient")
        cur.execute("ANALYZE review")
        cur.execute("ANALYZE recipe_tag")
    conn.commit()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, choices=sorted(ADAPTERS))
    ap.add_argument("--root", default="data/raw")
    ap.add_argument(
        "--dsn",
        default=os.environ.get(
            "DATABASE_URL", "postgresql://recipes:recipes@localhost:5433/recipes"
        ),
    )
    ap.add_argument(
        "--skip-review-text",
        action="store_true",
        help="Store ratings but drop review prose (~350 MB saved).",
    )
    ap.add_argument(
        "--reset", action="store_true", help="Drop this source's rows first."
    )
    args = ap.parse_args()

    adapter = ADAPTERS[args.source](args.root)
    t0 = time.time()

    with psycopg.connect(args.dsn, autocommit=False) as conn:
        apply_migration(conn, "001_init.sql")
        sid = upsert_source(conn, adapter.meta)
        log("source '" + adapter.meta.slug + "' -> id=" + str(sid))

        if args.reset:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM recipe WHERE source_id=%s", (sid,))
            conn.commit()
            log("reset: existing rows deleted")

        log("pass 1/3: recipes")
        n_rec = load_recipes(conn, adapter, sid)
        log("  " + format(n_rec, ",") + " recipes")

        log("building id map")
        ids = id_map(conn, sid)
        log("  " + format(len(ids), ",") + " ids")

        log("pass 2/3: ingredients, tags, nutrition")
        n_ing, n_tag, n_nut = load_children(conn, args.dsn, adapter, ids)
        log(
            "  "
            + format(n_ing, ",")
            + " ingredients | "
            + format(n_tag, ",")
            + " tag links | "
            + format(n_nut, ",")
            + " nutrition"
        )

        log("pass 3/3: reviews")
        n_rev = load_reviews(conn, adapter, ids, not args.skip_review_text)
        log("  " + format(n_rev, ",") + " reviews")

        apply_migration(conn, "002_search.sql")
        finalize(conn, sid)

        log("building pantry token index")
        from build_tokens import build as build_tokens

        log("  " + format(build_tokens(conn), ",") + " tokens")

    log("done in " + format(time.time() - t0, ".1f") + "s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
