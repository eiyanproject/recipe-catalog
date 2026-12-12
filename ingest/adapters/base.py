"""Source-agnostic ingest contract.

Every dataset gets one adapter that yields CanonicalRecipe objects. The loader
knows nothing about any specific source, so adding Wikibooks or TheMealDB is a
new file here plus a row in SOURCES -- never a change to load.py or the schema.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date


@dataclass(slots=True)
class CanonicalIngredient:
    raw_text: str
    qty: float | None = None
    unit: str | None = None
    name_normalized: str | None = None


@dataclass(slots=True)
class CanonicalNutrition:
    calories: float | None = None
    total_fat_pdv: float | None = None
    sugar_pdv: float | None = None
    sodium_pdv: float | None = None
    protein_pdv: float | None = None
    sat_fat_pdv: float | None = None
    carbs_pdv: float | None = None


@dataclass(slots=True)
class CanonicalRecipe:
    external_id: str
    title: str
    description: str | None = None
    instructions: list[str] = field(default_factory=list)
    ingredients: list[CanonicalIngredient] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    servings: int | None = None
    minutes: int | None = None
    image_url: str | None = None
    submitted: date | None = None
    nutrition: CanonicalNutrition | None = None


@dataclass(slots=True)
class SourceMeta:
    slug: str
    name: str
    url: str
    license: str
    commercial_ok: bool
    attribution_required: bool
    attribution_text: str


class BaseAdapter:
    """Subclass per dataset. Must set `meta` and implement `recipes()`."""

    meta: SourceMeta

    def __init__(self, root: str) -> None:
        self.root = root

    def recipes(self) -> Iterator[CanonicalRecipe]:
        raise NotImplementedError

    def reviews(self) -> Iterator[tuple]:
        """Yield (id, external_recipe_id, user_id, rating, review, date).

        Optional -- most sources have none.
        """
        return iter(())
