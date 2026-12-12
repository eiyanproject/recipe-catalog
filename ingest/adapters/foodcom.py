"""Food.com adapter (Kaggle: shuyangli94/food-com-recipes-and-user-interactions).

Shape notes discovered by inspecting the real CSVs:
  * `ingredients` is already cleaned to bare names -- NO quantities or units.
    Recipe scaling is therefore impossible from this source; we still route the
    names through normalize_name so pantry search shares one key space.
  * `nutrition` ships inline as [cal, fat, sugar, sodium, protein, satfat, carbs]
    where every field except calories is a percent-daily-value.
  * `minutes` contains int32 sentinels (2147483647) and zeros -- both clamped.
  * There are no images in this dataset.
  * list-ish columns are Python literals, not JSON, so ast.literal_eval.
"""

from __future__ import annotations

import ast
import csv
import os
from collections.abc import Iterator
from datetime import date, datetime

from ingredient_parser import normalize_name

from .base import (
    BaseAdapter,
    CanonicalIngredient,
    CanonicalNutrition,
    CanonicalRecipe,
    SourceMeta,
)

csv.field_size_limit(10**7)

# A week. Anything above is a data-entry artifact, not a slow braise.
MAX_MINUTES = 60 * 24 * 7


def _lit(cell: str) -> list:
    if not cell:
        return []
    try:
        v = ast.literal_eval(cell)
        return list(v) if isinstance(v, (list, tuple)) else []
    except (ValueError, SyntaxError):
        return []


def _d(cell: str) -> date | None:
    try:
        return datetime.strptime(cell, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


class FoodComAdapter(BaseAdapter):
    meta = SourceMeta(
        slug="foodcom",
        name="Food.com Recipes and Interactions",
        url="https://www.kaggle.com/datasets/shuyangli94/food-com-recipes-and-user-interactions",
        license="Scraped from Food.com; license unspecified by uploader",
        # Deliberately False: the upload states no license, so this source is
        # excluded from public deployments by PUBLIC_ONLY. See DEPLOY-LXC.md.
        commercial_ok=False,
        attribution_required=True,
        attribution_text="Data from Food.com via Kaggle (shuyangli94).",
    )

    RECIPES = "RAW_recipes.csv"
    INTERACTIONS = "RAW_interactions.csv"

    def recipes(self) -> Iterator[CanonicalRecipe]:
        path = os.path.join(self.root, self.RECIPES)
        with open(path, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                title = (row.get("name") or "").strip()
                if not title:
                    continue

                minutes = None
                try:
                    m = int(row.get("minutes") or 0)
                    if 0 < m <= MAX_MINUTES:
                        minutes = m
                except ValueError:
                    pass

                ings = [
                    CanonicalIngredient(raw_text=t, name_normalized=normalize_name(t))
                    for t in (str(x).strip() for x in _lit(row.get("ingredients", "")))
                    if t
                ]

                nut = None
                vals = _lit(row.get("nutrition", ""))
                if len(vals) == 7:
                    try:
                        f = [float(v) for v in vals]
                        nut = CanonicalNutrition(*f)
                    except (TypeError, ValueError):
                        nut = None

                yield CanonicalRecipe(
                    external_id=row["id"],
                    title=title,
                    description=(row.get("description") or "").strip() or None,
                    instructions=[
                        str(s).strip()
                        for s in _lit(row.get("steps", ""))
                        if str(s).strip()
                    ],
                    ingredients=ings,
                    tags=[
                        str(t).strip()
                        for t in _lit(row.get("tags", ""))
                        if str(t).strip()
                    ],
                    minutes=minutes,
                    submitted=_d(row.get("submitted", "")),
                    nutrition=nut,
                )

    def reviews(self) -> Iterator[tuple]:
        path = os.path.join(self.root, self.INTERACTIONS)
        if not os.path.exists(path):
            return
        with open(path, encoding="utf-8", newline="") as fh:
            for i, row in enumerate(csv.DictReader(fh)):
                try:
                    rating = int(row["rating"]) if row.get("rating") else None
                except ValueError:
                    rating = None
                yield (
                    i,
                    row["recipe_id"],
                    row.get("user_id") or None,
                    rating,
                    (row.get("review") or "").strip() or None,
                    _d(row.get("date", "")),
                )
