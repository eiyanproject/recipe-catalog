from fastapi import APIRouter, HTTPException, Query

from ..config import get_settings
from ..db import cursor
from ..schemas import (
    IngredientOut,
    NutritionOut,
    RecipeDetail,
    ReviewOut,
)

router = APIRouter()

FOODCOM_URL = "https://www.food.com/recipe/{external_id}"


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_recipe(
    recipe_id: int, review_limit: int = Query(8, ge=0, le=50)
) -> RecipeDetail:
    s = get_settings()
    with cursor() as cur:
        cur.execute(
            """
            SELECT r.id, r.title, r.description, r.instructions, r.minutes,
                   r.servings, r.n_ingredients, r.n_steps, r.avg_rating,
                   r.review_count, r.image_url, r.submitted, r.external_id,
                   src.slug AS source, src.commercial_ok, src.attribution_text,
                   n.calories, n.total_fat_pdv, n.sugar_pdv, n.sodium_pdv,
                   n.protein_pdv, n.sat_fat_pdv, n.carbs_pdv, n.provenance
            FROM recipe r
            JOIN source src ON src.id = r.source_id
            LEFT JOIN nutrition n ON n.recipe_id = r.id
            WHERE r.id = %s
            """,
            (recipe_id,),
        )
        row = cur.fetchone()
        if not row or (s.public_only and not row["commercial_ok"]):
            raise HTTPException(status_code=404, detail="Recipe not found")

        cur.execute(
            "SELECT position, raw_text, qty, unit, name_normalized"
            " FROM ingredient WHERE recipe_id = %s ORDER BY position",
            (recipe_id,),
        )
        ingredients = [IngredientOut(**r) for r in cur.fetchall()]

        cur.execute(
            "SELECT t.name FROM recipe_tag rt JOIN tag t ON t.id = rt.tag_id"
            " WHERE rt.recipe_id = %s ORDER BY t.name",
            (recipe_id,),
        )
        tags = [r["name"] for r in cur.fetchall()]

        reviews: list[ReviewOut] = []
        if review_limit:
            # Highest-rated with actual prose first; empty-text ratings are
            # already counted in the rollup and add nothing to read.
            cur.execute(
                "SELECT rating, review, date FROM review"
                " WHERE recipe_id = %s AND review IS NOT NULL"
                " ORDER BY rating DESC NULLS LAST, date DESC LIMIT %s",
                (recipe_id, review_limit),
            )
            reviews = [ReviewOut(**r) for r in cur.fetchall()]

    nutrition = None
    if row["calories"] is not None:
        nutrition = NutritionOut(
            calories=row["calories"],
            total_fat_pdv=row["total_fat_pdv"],
            sugar_pdv=row["sugar_pdv"],
            sodium_pdv=row["sodium_pdv"],
            protein_pdv=row["protein_pdv"],
            sat_fat_pdv=row["sat_fat_pdv"],
            carbs_pdv=row["carbs_pdv"],
            provenance=row["provenance"],
        )

    source_url = None
    if row["source"] == "foodcom":
        source_url = FOODCOM_URL.format(external_id=row["external_id"])

    return RecipeDetail(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        instructions=list(row["instructions"] or []),
        minutes=row["minutes"],
        n_ingredients=row["n_ingredients"],
        n_steps=row["n_steps"],
        avg_rating=row["avg_rating"],
        review_count=row["review_count"],
        image_url=row["image_url"],
        source=row["source"],
        calories=row["calories"],
        tags=tags,
        ingredients=ingredients,
        nutrition=nutrition,
        submitted=row["submitted"],
        external_id=row["external_id"],
        source_url=source_url,
        attribution=row["attribution_text"],
        reviews=reviews,
    )


@router.get("/recipes/{recipe_id}/similar")
def similar(recipe_id: int, limit: int = Query(6, ge=1, le=24)) -> dict:
    """Recipes sharing the most ingredients. Cheap 'you might also like'."""
    s = get_settings()
    pub = " AND src.commercial_ok" if s.public_only else ""
    with cursor() as cur:
        # Fixed SQL fragments chosen in code; every value is a psycopg %s parameter.
        # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        cur.execute(
            """
            WITH mine AS (
                SELECT DISTINCT name_normalized AS n
                FROM ingredient WHERE recipe_id = %s AND name_normalized <> ''
            )
            SELECT r.id, r.title, r.minutes, r.avg_rating, r.review_count,
                   r.image_url, src.slug AS source,
                   count(DISTINCT i.name_normalized) AS shared
            FROM ingredient i
            JOIN mine m ON m.n = i.name_normalized
            JOIN recipe r ON r.id = i.recipe_id
            JOIN source src ON src.id = r.source_id
            WHERE i.recipe_id <> %s
            """
            + pub
            + """
            GROUP BY r.id, src.slug
            ORDER BY shared DESC, r.review_count DESC
            LIMIT %s
            """,
            (recipe_id, recipe_id, limit),
        )
        return {"results": cur.fetchall()}
