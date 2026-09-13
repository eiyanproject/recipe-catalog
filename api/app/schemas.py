# Aliased: the ReviewOut/RecipeDetail field named `date` would otherwise
# shadow the type inside the class body, and pydantic would resolve the
# annotation to Optional[None] and reject every real date.
from datetime import date as Date
from typing import Optional

from pydantic import BaseModel, Field


class SourceOut(BaseModel):
    slug: str
    name: str
    url: Optional[str] = None
    license: str
    commercial_ok: bool
    attribution_text: Optional[str] = None


class NutritionOut(BaseModel):
    """Food.com ships calories absolute and the rest as percent-daily-value.

    pdv fields are NOT grams. The UI labels them as %DV for that reason.
    """
    calories: Optional[float] = None
    total_fat_pdv: Optional[float] = None
    sugar_pdv: Optional[float] = None
    sodium_pdv: Optional[float] = None
    protein_pdv: Optional[float] = None
    sat_fat_pdv: Optional[float] = None
    carbs_pdv: Optional[float] = None
    provenance: Optional[str] = None


class IngredientOut(BaseModel):
    position: int
    raw_text: str
    qty: Optional[float] = None
    unit: Optional[str] = None
    name_normalized: Optional[str] = None


class RecipeCard(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    minutes: Optional[int] = None
    n_ingredients: Optional[int] = None
    n_steps: Optional[int] = None
    avg_rating: Optional[float] = None
    review_count: int = 0
    image_url: Optional[str] = None
    source: str
    calories: Optional[float] = None
    tags: list[str] = Field(default_factory=list)


class PantryCard(RecipeCard):
    matched: int
    missing: int
    missing_names: list[str] = Field(default_factory=list)


class ReviewOut(BaseModel):
    rating: Optional[int] = None
    review: Optional[str] = None
    date: Optional[Date] = None


class RecipeDetail(RecipeCard):
    instructions: list[str] = Field(default_factory=list)
    ingredients: list[IngredientOut] = Field(default_factory=list)
    nutrition: Optional[NutritionOut] = None
    submitted: Optional[Date] = None
    external_id: Optional[str] = None
    source_url: Optional[str] = None
    attribution: Optional[str] = None
    reviews: list[ReviewOut] = Field(default_factory=list)


class SearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    took_ms: int
    truncated: bool = False
    results: list[RecipeCard]


class PantryResponse(BaseModel):
    limit: int
    took_ms: int
    matched_terms: list[str]
    results: list[PantryCard]


class FacetValue(BaseModel):
    value: str
    count: int


class FacetsResponse(BaseModel):
    tags: list[FacetValue]
    cuisines: list[FacetValue]
    courses: list[FacetValue]
    sources: list[SourceOut]
    total_recipes: int
    # Corpus totals for the header strip. Computed once and cached with the
    # rest of the facet payload -- they only change on ingest.
    total_ingredients: int = 0
    total_reviews: int = 0
    total_tags: int = 0
