export interface RecipeCard {
  id: number;
  title: string;
  description: string | null;
  minutes: number | null;
  n_ingredients: number | null;
  n_steps: number | null;
  avg_rating: number | null;
  review_count: number;
  image_url: string | null;
  source: string;
  calories: number | null;
  tags: string[];
}

export interface PantryCard extends RecipeCard {
  matched: number;
  missing: number;
  missing_names: string[];
}

export interface Ingredient {
  position: number;
  raw_text: string;
  qty: number | null;
  unit: string | null;
  name_normalized: string | null;
}

export interface Nutrition {
  calories: number | null;
  total_fat_pdv: number | null;
  sugar_pdv: number | null;
  sodium_pdv: number | null;
  protein_pdv: number | null;
  sat_fat_pdv: number | null;
  carbs_pdv: number | null;
  provenance: string | null;
}

export interface Review {
  rating: number | null;
  review: string | null;
  date: string | null;
}

export interface RecipeDetail extends RecipeCard {
  instructions: string[];
  ingredients: Ingredient[];
  nutrition: Nutrition | null;
  submitted: string | null;
  external_id: string | null;
  source_url: string | null;
  attribution: string | null;
  reviews: Review[];
}

export interface SearchResponse {
  total: number;
  limit: number;
  offset: number;
  took_ms: number;
  /** True when relevance was ranked over the bounded pool, not every match. */
  truncated: boolean;
  results: RecipeCard[];
}

export interface PantryResponse {
  limit: number;
  took_ms: number;
  matched_terms: string[];
  results: PantryCard[];
}

export interface FacetValue {
  value: string;
  count: number;
}

export interface Source {
  slug: string;
  name: string;
  url: string | null;
  license: string;
  commercial_ok: boolean;
  attribution_text: string | null;
}

export interface Facets {
  tags: FacetValue[];
  cuisines: FacetValue[];
  courses: FacetValue[];
  sources: Source[];
  total_recipes: number;
  total_ingredients: number;
  total_reviews: number;
  total_tags: number;
}

const BASE = "/api";

async function get<T>(path: string, params?: Record<string, unknown>): Promise<T> {
  const url = new URL(BASE + path, window.location.origin);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v === undefined || v === null || v === "") continue;
      if (Array.isArray(v)) v.forEach((x) => url.searchParams.append(k, String(x)));
      else url.searchParams.set(k, String(v));
    }
  }
  const res = await fetch(url.toString());
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

export const api = {
  search: (p: Record<string, unknown>) => get<SearchResponse>("/search", p),
  recipe: (id: number) => get<RecipeDetail>(`/recipes/${id}`),
  similar: (id: number) => get<{ results: RecipeCard[] }>(`/recipes/${id}/similar`),
  facets: () => get<Facets>("/facets"),
  pantry: (p: Record<string, unknown>) => get<PantryResponse>("/pantry", p),
};
