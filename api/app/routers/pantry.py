"""Pantry search -- "what can I cook with what I have".

The feature this dataset is uniquely good for: Food.com ships pre-cleaned
ingredient names, so matching is a text join rather than an NLP problem.

Matching is substring-on-normalized-name via the pg_trgm index, so a pantry
entry of "chicken" hits "boneless skinless chicken breast". That is deliberately
generous -- users think in ingredients, not in recipe phrasing.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi import APIRouter, Query

from ..config import get_settings
from ..db import cursor
from ..schemas import PantryCard, PantryResponse

# Reuse the ingest normaliser so pantry terms land in the same key space the
# ingredient rows were written with -- a divergence here silently breaks every
# pantry match. The repo layout (api/app/routers/..) and the container layout
# (/app/app/routers/.., ingest at /app/ingest) put it at different depths.
_here = Path(__file__).resolve()
for _cand in (p / "ingest" for p in _here.parents):
    if (_cand / "ingredient_parser.py").is_file():
        sys.path.insert(0, str(_cand))
        break
else:  # pragma: no cover - misdeployment
    raise RuntimeError("ingest/ingredient_parser.py not found; pantry cannot normalise")

from ingredient_parser import normalize_name  # noqa: E402

router = APIRouter()

# Ubiquitous staples would otherwise dominate every match and make ranking
# meaningless -- nearly every recipe contains salt.
STAPLES = {"salt", "water", "pepper", "black pepper", "sugar", "olive oil", "oil"}


@router.get("/pantry", response_model=PantryResponse)
def pantry(
    have: list[str] = Query(..., description="Repeatable ingredient terms"),
    max_missing: int = Query(3, ge=0, le=20),
    min_matched: int = Query(2, ge=1, le=20),
    max_minutes: int | None = Query(None, ge=1),
    ignore_staples: bool = Query(True),
    limit: int = Query(24, ge=1, le=100),
) -> PantryResponse:
    s = get_settings()
    t0 = time.perf_counter()

    terms = []
    for raw in have:
        for piece in raw.split(","):
            n = normalize_name(piece)
            if n and (not ignore_staples or n not in STAPLES):
                terms.append(n)
    terms = sorted(set(terms))

    if not terms:
        return PantryResponse(limit=limit, took_ms=0, matched_terms=[], results=[])

    where = ["r.n_ingredients IS NOT NULL"]
    params: list = [terms]
    if max_minutes is not None:
        where.append("r.minutes IS NOT NULL AND r.minutes <= %s")
        params.append(max_minutes)
    if s.public_only:
        where.append("src.commercial_ok")

    sql = """
        WITH want AS (SELECT unnest(%s::text[]) AS term),
        hits AS (
            SELECT i.recipe_id, count(DISTINCT i.id) AS matched
            FROM ingredient i
            JOIN want w ON i.name_normalized LIKE '%%' || w.term || '%%'
            GROUP BY i.recipe_id
            HAVING count(DISTINCT i.id) >= %s
        )
        SELECT r.id, r.title, r.description, r.minutes, r.n_ingredients, r.n_steps,
               r.avg_rating, r.review_count, r.image_url, src.slug AS source,
               n.calories, h.matched,
               GREATEST(r.n_ingredients - h.matched, 0) AS missing,
               COALESCE((SELECT array_agg(t.name ORDER BY t.name)
                         FROM recipe_tag rt JOIN tag t ON t.id = rt.tag_id
                         WHERE rt.recipe_id = r.id), '{}') AS tags,
               COALESCE((SELECT array_agg(DISTINCT i2.name_normalized)
                         FROM ingredient i2
                         WHERE i2.recipe_id = r.id
                           AND i2.name_normalized <> ''
                           AND NOT EXISTS (
                               SELECT 1 FROM want w2
                               WHERE i2.name_normalized LIKE '%%' || w2.term || '%%'
                           )), '{}') AS missing_names
        FROM hits h
        JOIN recipe r ON r.id = h.recipe_id
        JOIN source src ON src.id = r.source_id
        LEFT JOIN nutrition n ON n.recipe_id = r.id
        WHERE """ + " AND ".join(where) + """
          AND GREATEST(r.n_ingredients - h.matched, 0) <= %s
        ORDER BY missing ASC, h.matched DESC,
                 r.avg_rating DESC NULLS LAST, r.review_count DESC
        LIMIT %s
    """
    # param order: terms(CTE), min_matched(HAVING), <filters>, max_missing, limit
    ordered = [terms, min_matched] + params[1:] + [max_missing, limit]

    with cursor() as cur:
        cur.execute(sql, ordered)
        rows = cur.fetchall()

    return PantryResponse(
        limit=limit,
        took_ms=int((time.perf_counter() - t0) * 1000),
        matched_terms=terms,
        results=[PantryCard(**r) for r in rows],
    )
