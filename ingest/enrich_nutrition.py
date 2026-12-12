"""Phase 6: attach USDA FoodData Central nutrition to our ingredient vocabulary.

Why this is per-INGREDIENT and not per-recipe:
Food.com already ships per-recipe nutrition, and it ships ingredient names with
no quantities -- so a recipe total genuinely cannot be recomputed from parts.
What the corpus lacks is nutrition for the ~15k distinct ingredient NAMES, which
is what powers "show me low-sodium ingredients" and gives quantity-carrying
sources (TheMealDB, Wikibooks) a computable estimate.

Matching is trigram similarity against USDA descriptions, done in Postgres so
the 15k x 8k comparison never leaves the database. Every match records its
similarity score, so a consumer can threshold on confidence instead of trusting
a fuzzy hit blindly.

Source: USDA FoodData Central SR Legacy -- public domain, no account, 6 MB.

Usage:
    python ingest/enrich_nutrition.py
    python ingest/enrich_nutrition.py --min-similarity 0.5 --zip path/to.zip
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import sys
import time
import urllib.request
import zipfile

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SR_LEGACY = (
    "https://fdc.nal.usda.gov/fdc-datasets/"
    "FoodData_Central_sr_legacy_food_csv_2018-04.zip"
)

# FDC nutrient ids -> our column names.
NUTRIENTS = {
    "1008": "kcal",  # Energy (kcal)
    "1003": "protein_g",
    "1004": "fat_g",
    "1005": "carbs_g",
    "2000": "sugar_g",  # Sugars, total including NLEA
    "1063": "sugar_g",  # same measure under the older id, whichever is present
    "1079": "fiber_g",
    "1093": "sodium_mg",
}

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")
csv.field_size_limit(10**7)


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def fetch(dest: str, url: str) -> str:
    if os.path.exists(dest):
        log("using cached " + dest)
        return dest
    log("downloading " + url)
    req = urllib.request.Request(url, headers={"User-Agent": "recipe-catalog/0.1"})
    # Download URLs are constants in this file.
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as fh:
        fh.write(r.read())
    log("saved " + dest + " (" + format(os.path.getsize(dest), ",") + " bytes)")
    return dest


def _find(zf: zipfile.ZipFile, name: str) -> str:
    """Match on exact basename.

    A suffix match is wrong here: the archive also contains
    `sr_legacy_food.csv`, which ends with "food.csv", sorts earlier, and has
    only (fdc_id, NDB_number) -- so a suffix match silently yields zero foods.
    """
    for n in zf.namelist():
        if n.rsplit("/", 1)[-1].lower() == name.lower():
            return n
    raise FileNotFoundError(name + " not in archive: " + ", ".join(zf.namelist()[:10]))


def parse_usda(path: str) -> dict[int, dict]:
    """Return {fdc_id: {description, kcal, protein_g, ...}} per 100 g."""
    foods: dict[int, dict] = {}
    with zipfile.ZipFile(path) as zf:
        with zf.open(_find(zf, "food.csv")) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                try:
                    fid = int(row["fdc_id"])
                except (KeyError, ValueError):
                    continue
                desc = (row.get("description") or "").strip()
                if desc:
                    foods[fid] = {"description": desc}
        log("  " + format(len(foods), ",") + " USDA foods")

        with zf.open(_find(zf, "food_nutrient.csv")) as fh:
            n = 0
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                col = NUTRIENTS.get((row.get("nutrient_id") or "").strip())
                if not col:
                    continue
                try:
                    fid = int(row["fdc_id"])
                    val = float(row["amount"])
                except (KeyError, ValueError, TypeError):
                    continue
                f = foods.get(fid)
                if f is not None:
                    f[col] = val
                    n += 1
        log("  " + format(n, ",") + " nutrient values")
    return foods


def load_usda(conn: psycopg.Connection, foods: dict[int, dict]) -> int:
    with conn.cursor() as cur:
        cur.execute("TRUNCATE usda_food")
        stmt = (
            "COPY usda_food (fdc_id,description,kcal,protein_g,fat_g,carbs_g,"
            "sugar_g,fiber_g,sodium_mg) FROM STDIN"
        )
        with cur.copy(stmt) as cp:
            for fid, f in foods.items():
                cp.write_row(
                    (
                        fid,
                        f["description"],
                        f.get("kcal"),
                        f.get("protein_g"),
                        f.get("fat_g"),
                        f.get("carbs_g"),
                        f.get("sugar_g"),
                        f.get("fiber_g"),
                        f.get("sodium_mg"),
                    )
                )
    conn.commit()
    return len(foods)


def match(conn: psycopg.Connection, min_sim: float) -> tuple[int, int]:
    """Trigram-match each distinct ingredient name to its closest USDA food."""
    with conn.cursor() as cur:
        # pg_trgm's % operator uses the GIN index; the similarity threshold is
        # set per-session so the index can prefilter before we rank.
        # SET takes no bind parameters, so the value is formatted in. min_sim
        # is argparse-typed float, so there is nothing injectable here.
        # SET takes no parameters; min_sim is forced to float above.
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        cur.execute("SET pg_trgm.similarity_threshold = " + repr(float(min_sim)))
        cur.execute("TRUNCATE ingredient_nutrition")

        log("  collecting distinct ingredient names")
        cur.execute("""
            CREATE TEMP TABLE _names ON COMMIT DROP AS
            SELECT name_normalized AS n, count(*) AS uses
            FROM ingredient
            WHERE name_normalized IS NOT NULL AND length(name_normalized) > 2
            GROUP BY name_normalized
        """)
        cur.execute("CREATE INDEX ON _names USING GIN (n gin_trgm_ops)")
        cur.execute("SELECT count(*) FROM _names")
        row = cur.fetchone()
        assert row is not None  # count(*) always returns a row
        total = row[0]
        log("  " + format(total, ",") + " distinct names to match")

        log("  matching (this is the slow part)")
        cur.execute("""
            INSERT INTO ingredient_nutrition
                (name_normalized, fdc_id, matched_desc, similarity, kcal,
                 protein_g, fat_g, carbs_g, sugar_g, fiber_g, sodium_mg, n_uses)
            SELECT m.n, m.fdc_id, m.description, m.sim, m.kcal, m.protein_g,
                   m.fat_g, m.carbs_g, m.sugar_g, m.fiber_g, m.sodium_mg, m.uses
            FROM _names nm
            CROSS JOIN LATERAL (
                SELECT nm.n, nm.uses, u.fdc_id, u.description,
                       similarity(nm.n, u.description) AS sim,
                       u.kcal, u.protein_g, u.fat_g, u.carbs_g,
                       u.sugar_g, u.fiber_g, u.sodium_mg
                FROM usda_food u
                -- Single %, not %%: psycopg only unescapes when bind
                -- parameters are passed, and this execute() has none.
                WHERE u.description % nm.n
                ORDER BY similarity(nm.n, u.description) DESC,
                         length(u.description) ASC
                LIMIT 1
            ) m
        """)
        matched = cur.rowcount
    conn.commit()
    return total, matched


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--dsn",
        default=os.environ.get(
            "DATABASE_URL", "postgresql://recipes:recipes@localhost:5433/recipes"
        ),
    )
    ap.add_argument("--zip", default="data/raw/usda_sr_legacy.zip")
    ap.add_argument("--url", default=SR_LEGACY)
    ap.add_argument(
        "--min-similarity",
        type=float,
        default=0.45,
        help="Trigram floor. Lower = more matches, more nonsense.",
    )
    args = ap.parse_args()

    t0 = time.time()
    path = fetch(args.zip, args.url)

    log("parsing USDA archive")
    foods = parse_usda(path)

    with psycopg.connect(args.dsn) as conn:
        with (
            open(
                os.path.join(MIGRATIONS, "003_enrichment.sql"), encoding="utf-8"
            ) as fh,
            conn.cursor() as cur,
        ):
            cur.execute(fh.read())
        conn.commit()
        log("applied 003_enrichment.sql")

        n = load_usda(conn, foods)
        log("loaded " + format(n, ",") + " USDA foods")

        total, matched = match(conn, args.min_similarity)
        pct = (matched / total * 100) if total else 0
        log(
            "matched "
            + format(matched, ",")
            + " / "
            + format(total, ",")
            + " names ("
            + format(pct, ".1f")
            + "%)"
        )

        with conn.cursor() as cur:
            cur.execute("ANALYZE usda_food")
            cur.execute("ANALYZE ingredient_nutrition")
            cur.execute("""
                SELECT count(*) FILTER (WHERE similarity >= 0.7) AS high,
                       count(*) FILTER (WHERE similarity >= 0.55 AND similarity < 0.7) AS mid,
                       count(*) FILTER (WHERE similarity < 0.55) AS low
                FROM ingredient_nutrition
            """)
            row = cur.fetchone()
            assert row is not None  # an aggregate always returns a row
            hi, mid, low = row
            log(
                "  confidence: high(>=.70)="
                + format(hi, ",")
                + "  medium="
                + format(mid, ",")
                + "  low(<.55)="
                + format(low, ",")
            )
        conn.commit()

    log("done in " + format(time.time() - t0, ".1f") + "s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
