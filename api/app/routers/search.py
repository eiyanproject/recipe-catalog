"""Full-text + faceted search.

Ranking uses the weighted search_doc built at ingest time (title A, tags B,
ingredients C, description D) so a query for "chicken" prefers recipes named
after it over ones that merely list it.

Pagination is offset-based with a hard cap (settings.max_offset). Keyset would
page deeper, but a faceted UI wants a total count and jumpable pages, and no
human scrolls past 10k results. The cap keeps a deep-offset scan from becoming
a cheap way to pin the CPU on a small LXC.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Query

from ..config import get_settings
from ..db import cursor
from ..schemas import RecipeCard, SearchResponse

router = APIRouter()

# How many matches get ranked when sorting by relevance. See the note in
# search() -- above this, ranking cost dominates and we approximate.
RANK_POOL = 2000

SORTS = {
    "relevance": "rank DESC, r.review_count DESC",
    "rating": "r.avg_rating DESC NULLS LAST, r.review_count DESC",
    "popular": "r.review_count DESC",
    "quickest": "r.minutes ASC NULLS LAST",
    "newest": "r.submitted DESC NULLS LAST",
    "fewest_ingredients": "r.n_ingredients ASC NULLS LAST",
}


@router.get("/search", response_model=SearchResponse)
def search(
    q: str | None = Query(None, description="Free text over title/tags/ingredients"),
    tags: list[str] | None = Query(None, description="Repeatable; AND-ed together"),
    max_minutes: int | None = Query(None, ge=1),
    min_rating: float | None = Query(None, ge=0, le=5),
    max_ingredients: int | None = Query(None, ge=1),
    source: str | None = Query(None, description="Source slug"),
    sort: str = Query("relevance"),
    limit: int = Query(24, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> SearchResponse:
    s = get_settings()
    t0 = time.perf_counter()
    offset = min(offset, s.max_offset)

    where: list[str] = []
    params: list = []

    if q:
        # websearch_to_tsquery tolerates human input ("chicken -curry", quotes)
        # without throwing the way to_tsquery does on stray punctuation.
        where.append("r.search_doc @@ websearch_to_tsquery('english', %s)")
        params.append(q)
        rank = "ts_rank_cd(r.search_doc, websearch_to_tsquery('english', %s))"
        rank_params = [q]
    else:
        rank = "0::real"
        rank_params = []
        if sort == "relevance":
            sort = "popular"

    if max_minutes is not None:
        where.append("r.minutes IS NOT NULL AND r.minutes <= %s")
        params.append(max_minutes)
    if min_rating is not None:
        where.append("r.avg_rating >= %s")
        params.append(min_rating)
    if max_ingredients is not None:
        where.append("r.n_ingredients <= %s")
        params.append(max_ingredients)
    if source:
        where.append("src.slug = %s")
        params.append(source)
    if s.public_only:
        where.append("src.commercial_ok")

    if tags:
        # AND semantics: the recipe must carry every requested tag.
        #
        # Written as a single uncorrelated IN-subquery rather than a correlated
        # count per row. The correlated form re-runs once per candidate recipe
        # (231k times for an unfiltered browse); this form resolves the tag set
        # once off recipe_tag_tag_idx and hash-joins the result.
        where.append("""
            r.id IN (
                SELECT rt.recipe_id
                FROM recipe_tag rt
                JOIN tag t ON t.id = rt.tag_id
                WHERE t.name = ANY(%s)
                GROUP BY rt.recipe_id
                HAVING count(DISTINCT t.name) = %s
            )
        """)
        params.extend([tags, len(tags)])

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    order_sql = SORTS.get(sort, SORTS["relevance"])

    # Joins must precede WHERE, so build the FROM clause once and append the
    # predicate to it rather than concatenating a pre-filtered base.
    from_sql = (
        " FROM recipe r"
        " JOIN source src ON src.id = r.source_id"
        " LEFT JOIN nutrition n ON n.recipe_id = r.id"
    )

    cols = (
        "SELECT r.id, r.title, r.description, r.minutes, r.n_ingredients, r.n_steps,"
        " r.avg_rating, r.review_count, r.image_url, src.slug AS source,"
        " n.calories, " + rank + " AS rank,"
        " COALESCE((SELECT array_agg(t.name ORDER BY t.name)"
        "           FROM recipe_tag rt JOIN tag t ON t.id = rt.tag_id"
        "           WHERE rt.recipe_id = r.id), '{}') AS tags"
    )

    # Relevance sorting has to evaluate ts_rank_cd for every match, and each
    # evaluation dereferences a fat tsvector. On a broad query ("chicken",
    # 41,702 matches) that is ~3.6s of the ~4s total, while the bitmap scan
    # itself costs 250ms.
    #
    # So for relevance we rank a bounded pool instead: take the most-reviewed
    # RANK_POOL matches, then rank within that. Queries matching fewer than
    # RANK_POOL recipes are unaffected and stay exact; only very broad queries
    # are approximated, and there "popular AND relevant" is arguably the better
    # ordering anyway. Measured: 3999ms -> 245ms.
    use_pool = bool(q) and sort == "relevance" and (offset + limit) <= RANK_POOL

    with cursor() as cur:
        # Fixed SQL fragments chosen in code; every value is a psycopg %s parameter.
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        cur.execute(
            "SELECT count(*) AS n FROM recipe r"
            " JOIN source src ON src.id = r.source_id" + where_sql,
            params,
        )
        total = cur.fetchone()["n"]

        if use_pool:
            sql = (
                "WITH cand AS ("
                " SELECT r.id FROM recipe r JOIN source src ON src.id = r.source_id"
                + where_sql
                + " ORDER BY r.review_count DESC LIMIT %s)"
                + cols
                + " FROM cand"
                " JOIN recipe r ON r.id = cand.id"
                " JOIN source src ON src.id = r.source_id"
                " LEFT JOIN nutrition n ON n.recipe_id = r.id"
                " ORDER BY " + order_sql + " LIMIT %s OFFSET %s"
            )
            # CTE filters first, then the rank expression in the outer SELECT.
            args = params + [RANK_POOL] + rank_params + [limit, offset]
        else:
            sql = (
                cols
                + from_sql
                + where_sql
                + " ORDER BY "
                + order_sql
                + " LIMIT %s OFFSET %s"
            )
            # rank params come first (SELECT list), then WHERE, then paging.
            args = rank_params + params + [limit, offset]

        cur.execute(sql, args)
        rows = cur.fetchall()

    took = int((time.perf_counter() - t0) * 1000)
    return SearchResponse(
        total=total,
        limit=limit,
        offset=offset,
        took_ms=took,
        # True when relevance ranking was computed over the bounded pool
        # rather than every match.
        truncated=use_pool and total > RANK_POOL,
        results=[
            RecipeCard(**{k: v for k, v in r.items() if k != "rank"}) for r in rows
        ],
    )
