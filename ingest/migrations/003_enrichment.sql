-- 003_enrichment.sql -- Phase 6. USDA FoodData Central reference nutrition,
-- matched to our normalized ingredient names.
--
-- Food.com already ships per-recipe nutrition, so this exists to (a) give
-- per-INGREDIENT nutrition the source never had, and (b) let sources without
-- nutrition (TheMealDB, Wikibooks) get an estimate computed from quantities.

CREATE TABLE IF NOT EXISTS usda_food (
    fdc_id      INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    -- per 100 g
    kcal        REAL,
    protein_g   REAL,
    fat_g       REAL,
    carbs_g     REAL,
    sugar_g     REAL,
    fiber_g     REAL,
    sodium_mg   REAL
);

CREATE INDEX IF NOT EXISTS usda_food_desc_trgm ON usda_food USING GIN (description gin_trgm_ops);

-- One row per distinct normalized ingredient name in the corpus.
CREATE TABLE IF NOT EXISTS ingredient_nutrition (
    name_normalized TEXT PRIMARY KEY,
    fdc_id          INTEGER,
    matched_desc    TEXT,
    similarity      REAL,
    kcal            REAL,
    protein_g       REAL,
    fat_g           REAL,
    carbs_g         REAL,
    sugar_g         REAL,
    fiber_g         REAL,
    sodium_mg       REAL,
    n_uses          INTEGER NOT NULL DEFAULT 0
);
