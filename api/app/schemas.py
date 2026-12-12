# Aliased: the ReviewOut/RecipeDetail field named `date` would otherwise
# shadow the type inside the class body, and pydantic would resolve the
# annotation to Optional[None] and reject every real date.
from datetime import date as Date

from pydantic import BaseModel, Field


class SourceOut(BaseModel):
    slug: str
    name: str
    url: str | None = None
    license: str
    commercial_ok: bool
    attribution_text: str | None = None


class NutritionOut(BaseModel):
    """Food.com ships calories absolute and the rest as percent-daily-value.

    pdv fields are NOT grams. The UI labels them as %DV for that reason.
    """

    calories: float | None = None
    total_fat_pdv: float | None = None
    sugar_pdv: float | None = None
    sodium_pdv: float | None = None
    protein_pdv: float | None = None
    sat_fat_pdv: float | None = None
    carbs_pdv: float | None = None
    provenance: str | None = None


class IngredientOut(BaseModel):
    position: int
    raw_text: str
    qty: float | None = None
    unit: str | None = None
    name_normalized: str | None = None


class RecipeCard(BaseModel):
    id: int
    title: str
    description: str | None = None
    minutes: int | None = None
    n_ingredients: int | None = None
    n_steps: int | None = None
    avg_rating: float | None = None
    review_count: int = 0
    image_url: str | None = None
    source: str
    calories: float | None = None
    tags: list[str] = Field(default_factory=list)


class PantryCard(RecipeCard):
    matched: int
    missing: int
    missing_names: list[str] = Field(default_factory=list)


class ReviewOut(BaseModel):
    rating: int | None = None
    review: str | None = None
    date: Date | None = None


class RecipeDetail(RecipeCard):
    instructions: list[str] = Field(default_factory=list)
    ingredients: list[IngredientOut] = Field(default_factory=list)
    nutrition: NutritionOut | None = None
    submitted: Date | None = None
    external_id: str | None = None
    source_url: str | None = None
    attribution: str | None = None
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
