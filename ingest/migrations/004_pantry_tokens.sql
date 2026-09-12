-- 004_pantry_tokens.sql -- denormalised word index for pantry search.
--
-- Pantry matching was `name_normalized LIKE '%term%'` against the 2.1M-row
-- ingredient table. pg_trgm indexes that, but each term still costs a bitmap
-- heap scan over a wide table (~735ms x one per term, measured).
--
-- Splitting names into words once at ingest turns that into an index-only
-- equality probe on a narrow two-column table.
--
-- Behaviour note: a multi-word pantry term ("olive oil") is flattened to its
-- words, so it matches an ingredient carrying ANY of them. That is slightly
-- more generous than the old substring match, which is in keeping with the
-- feature -- people think in ingredients, not in recipe phrasing.

CREATE TABLE IF NOT EXISTS ingredient_token (
    ingredient_id BIGINT NOT NULL,
    recipe_id     BIGINT NOT NULL,
    token         TEXT   NOT NULL
);

-- Covering order: probe by token, aggregate by recipe, count distinct
-- ingredients -- all satisfiable from the index alone.
CREATE INDEX IF NOT EXISTS ingredient_token_idx
    ON ingredient_token (token, recipe_id, ingredient_id);
