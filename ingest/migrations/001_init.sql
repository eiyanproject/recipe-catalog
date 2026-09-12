-- 001_init.sql — canonical cross-source recipe schema.
-- Every row carries its source so a public deployment can filter to
-- commercially-safe licenses with a WHERE clause.

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE TABLE IF NOT EXISTS source (
    id                   SMALLSERIAL PRIMARY KEY,
    slug                 TEXT NOT NULL UNIQUE,
    name                 TEXT NOT NULL,
    url                  TEXT,
    license              TEXT NOT NULL,
    -- commercial_ok drives the public/private split at query time.
    commercial_ok        BOOLEAN NOT NULL DEFAULT FALSE,
    attribution_required BOOLEAN NOT NULL DEFAULT TRUE,
    attribution_text     TEXT,
    ingested_at          TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS recipe (
    id            BIGSERIAL PRIMARY KEY,
    source_id     SMALLINT NOT NULL REFERENCES source(id) ON DELETE CASCADE,
    external_id   TEXT NOT NULL,
    title         TEXT NOT NULL,
    description   TEXT,
    instructions  TEXT[] NOT NULL DEFAULT '{}',
    servings      INTEGER,
    minutes       INTEGER,
    image_url     TEXT,
    submitted     DATE,
    n_ingredients SMALLINT,
    n_steps       SMALLINT,
    -- denormalised review rollup; kept on recipe so search can sort by
    -- rating without touching the 700k-row review table.
    avg_rating    REAL,
    review_count  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (source_id, external_id)
);

CREATE TABLE IF NOT EXISTS ingredient (
    id              BIGSERIAL PRIMARY KEY,
    recipe_id       BIGINT NOT NULL REFERENCES recipe(id) ON DELETE CASCADE,
    position        SMALLINT NOT NULL,
    raw_text        TEXT NOT NULL,
    qty             REAL,
    unit            TEXT,
    -- name_normalized is the join key for pantry search and nutrition.
    name_normalized TEXT
);

CREATE TABLE IF NOT EXISTS tag (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- No primary key here on purpose. Bulk-loading 4.1M rows against a
-- (recipe_id, tag_id) unique index costs one index probe per row and turns a
-- 40-second insert into a 20-minute one. The uniqueness constraint is added
-- after the load, in 002_search.sql, where it builds in a single sort.
CREATE TABLE IF NOT EXISTS recipe_tag (
    recipe_id BIGINT NOT NULL REFERENCES recipe(id) ON DELETE CASCADE,
    tag_id    INTEGER NOT NULL REFERENCES tag(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS review (
    id        BIGINT PRIMARY KEY,
    recipe_id BIGINT NOT NULL REFERENCES recipe(id) ON DELETE CASCADE,
    user_id   BIGINT,
    rating    SMALLINT,
    review    TEXT,
    date      DATE
);

-- Nutrition is per-source-provided where available (Food.com ships it inline),
-- otherwise filled by the USDA/OFF enrichment job.
CREATE TABLE IF NOT EXISTS nutrition (
    recipe_id     BIGINT PRIMARY KEY REFERENCES recipe(id) ON DELETE CASCADE,
    calories      REAL,
    total_fat_pdv REAL,
    sugar_pdv     REAL,
    sodium_pdv    REAL,
    protein_pdv   REAL,
    sat_fat_pdv   REAL,
    carbs_pdv     REAL,
    provenance    TEXT NOT NULL DEFAULT 'source'
);
