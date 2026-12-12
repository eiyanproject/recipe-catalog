"""Facet values for the search sidebar.

Food.com tags are a flat bag mixing cuisines, courses, diets and noise
("time-to-make", "60-minutes-or-less"). We partition them into useful groups
with curated allow-lists rather than showing the raw 500+ tag soup.

Counts are cached in-process: they only change on ingest, and recomputing three
GROUP BYs over 2.5M tag links per page load would be the single most expensive
thing the API does.
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter

from ..config import get_settings
from ..db import cursor
from ..schemas import FacetsResponse, FacetValue, SourceOut

router = APIRouter()

CUISINES = [
    "italian",
    "mexican",
    "chinese",
    "indian",
    "french",
    "greek",
    "japanese",
    "thai",
    "spanish",
    "german",
    "korean",
    "vietnamese",
    "moroccan",
    "turkish",
    "caribbean",
    "cajun",
    "southern-united-states",
    "middle-eastern",
    "african",
    "brazilian",
    "russian",
    "irish",
    "polish",
    "hungarian",
    "portuguese",
    "indonesian",
    "filipino",
    "malaysian",
    "peruvian",
    "ethiopian",
    "cuban",
]

COURSES = [
    "desserts",
    "main-dish",
    "appetizers",
    "side-dishes",
    "soups-stews",
    "salads",
    "breakfast",
    "breads",
    "beverages",
    "snacks",
    "sauces",
    "lunch",
    "brunch",
    "condiments-etc",
    "pasta-rice-and-grains",
]

# Diet/attribute tags people actually filter on.
NOTABLE = [
    "vegetarian",
    "vegan",
    "low-carb",
    "low-fat",
    "low-cholesterol",
    "low-sodium",
    "gluten-free",
    "healthy",
    "kid-friendly",
    "easy",
    "beginner-cook",
    "for-1-or-2",
    "freezer-friendly",
    "no-cook",
    "one-dish-meal",
    "crock-pot-slow-cooker",
    "oven",
    "grilling",
    "holiday-event",
    "party",
    "dinner-party",
    "3-steps-or-less",
]


def _counts(cur, names: list[str], public_only: bool) -> list[FacetValue]:
    pub = (
        (
            " JOIN recipe r ON r.id = rt.recipe_id"
            " JOIN source src ON src.id = r.source_id AND src.commercial_ok"
        )
        if public_only
        else ""
    )
    # Fixed SQL fragments chosen in code; every value is a psycopg %s parameter.
    # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
    cur.execute(
        "SELECT t.name AS value, count(*) AS count"
        " FROM tag t JOIN recipe_tag rt ON rt.tag_id = t.id"
        + pub
        + " WHERE t.name = ANY(%s) GROUP BY t.name ORDER BY count DESC",
        (names,),
    )
    return [FacetValue(**r) for r in cur.fetchall()]


@lru_cache(maxsize=2)
def _facets(public_only: bool) -> FacetsResponse:
    with cursor() as cur:
        cuisines = _counts(cur, CUISINES, public_only)
        courses = _counts(cur, COURSES, public_only)
        tags = _counts(cur, NOTABLE, public_only)

        cur.execute(
            "SELECT slug, name, url, license, commercial_ok, attribution_text"
            " FROM source ORDER BY slug"
        )
        sources = [SourceOut(**r) for r in cur.fetchall()]

        pub = (
            " JOIN source src ON src.id = r.source_id AND src.commercial_ok"
            if public_only
            else ""
        )
        # Fixed SQL fragments chosen in code; every value is a psycopg %s parameter.
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        cur.execute("SELECT count(*) AS n FROM recipe r" + pub)
        total = cur.fetchone()["n"]

        # Exact, not estimates: these are headline figures. The cost is paid
        # once per process because the whole response is memoised.
        cur.execute("SELECT count(*) AS n FROM ingredient")
        n_ing = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM review")
        n_rev = cur.fetchone()["n"]
        cur.execute("SELECT count(*) AS n FROM tag")
        n_tag = cur.fetchone()["n"]

    return FacetsResponse(
        tags=tags,
        cuisines=cuisines,
        courses=courses,
        sources=sources,
        total_recipes=total,
        total_ingredients=n_ing,
        total_reviews=n_rev,
        total_tags=n_tag,
    )


@router.get("/facets", response_model=FacetsResponse)
def facets() -> FacetsResponse:
    return _facets(get_settings().public_only)


@router.post("/facets/refresh")
def refresh() -> dict:
    """Drop the facet cache. Call after an ingest run."""
    _facets.cache_clear()
    return {"ok": True}
