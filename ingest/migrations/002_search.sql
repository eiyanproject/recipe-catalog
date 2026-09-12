-- 002_search.sql — search structures. Applied AFTER bulk load: building these
-- indexes once over a full table is far cheaper than maintaining them per-row
-- during COPY.

ALTER TABLE recipe ADD COLUMN IF NOT EXISTS search_doc tsvector;

-- Weighted document: title (A) outranks tags (B) which outrank ingredients (C)
-- and description (D). Populated by ingest/load.py after COPY.
CREATE INDEX IF NOT EXISTS recipe_search_doc_idx ON recipe USING GIN (search_doc);
CREATE INDEX IF NOT EXISTS recipe_title_trgm_idx ON recipe USING GIN (title gin_trgm_ops);

CREATE INDEX IF NOT EXISTS recipe_minutes_idx      ON recipe (minutes) WHERE minutes IS NOT NULL;
CREATE INDEX IF NOT EXISTS recipe_rating_idx       ON recipe (avg_rating DESC NULLS LAST);
-- The default landing view is "most reviewed, no query", which without this
-- sorts all 231k rows on every page load (2.3s measured).
CREATE INDEX IF NOT EXISTS recipe_reviewcount_idx  ON recipe (review_count DESC);
CREATE INDEX IF NOT EXISTS recipe_source_idx       ON recipe (source_id);
CREATE INDEX IF NOT EXISTS ingredient_recipe_idx   ON ingredient (recipe_id);
CREATE INDEX IF NOT EXISTS ingredient_name_idx     ON ingredient (name_normalized);
CREATE INDEX IF NOT EXISTS ingredient_name_trgm_idx ON ingredient USING GIN (name_normalized gin_trgm_ops);
CREATE INDEX IF NOT EXISTS recipe_tag_tag_idx      ON recipe_tag (tag_id);
-- Deferred from 001 so the bulk insert runs unindexed; see the note there.
CREATE UNIQUE INDEX IF NOT EXISTS recipe_tag_pk_idx  ON recipe_tag (recipe_id, tag_id);
CREATE INDEX IF NOT EXISTS review_recipe_idx       ON review (recipe_id);
