"""Source-agnostic ingest contract.

Every dataset gets one adapter that yields CanonicalRecipe objects. The loader
knows nothing about any specific source, so adding Wikibooks or TheMealDB is a
new file here plus a row in SOURCES -- never a change to load.py or the schema.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterator, Optional


@dataclass(slots=True)
class CanonicalIngredient:
    raw_text: str
    qty: Optional[float] = None
    unit: Optional[str] = None
    name_normalized: Optional[str] = None


@dataclass(slots=True)
class CanonicalNutrition:
    calories: Optional[float] = None
    total_fat_pdv: Optional[float] = None
    sugar_pdv: Optional[float] = None
    sodium_pdv: Optional[float] = None
    protein_pdv: Optional[float] = None
    sat_fat_pdv: Optional[float] = None
    carbs_pdv: Optional[float] = None


@dataclass(slots=True)
class CanonicalRecipe:
    external_id: str
    title: str
    description: Optional[str] = None
    instructions: list[str] = field(default_factory=list)
    ingredients: list[CanonicalIngredient] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    servings: Optional[int] = None
    minutes: Optional[int] = None
    image_url: Optional[str] = None
    submitted: Optional[date] = None
    nutrition: Optional[CanonicalNutrition] = None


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
