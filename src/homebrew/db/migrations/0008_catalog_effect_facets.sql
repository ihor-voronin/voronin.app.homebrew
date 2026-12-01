-- The catalog filters by what an entry gives a character (spec 2026-12-02-granted-effects §5.1, §5.5; owner
-- decision 6: tags only automatic).
--
--   facets     (since 0004) also holds a row's effect facets once the app has read its latest version whole: `coverage`,
--              `effects`, `tags`, `spells`, an item's `attunement`, `charges`, `magic_bonus`, `base` (the app's
--              `catalog/domain/effect_facets.py`). The filters are `facets @> '{…}'`: a GIN index (jsonb_path_ops
--              serves exactly `@>`).
--   read_rev   the revision of the app's full read (`READ_REVISION`) the row's description lemmas and effect facets
--              were made by; NULL until the app has read the row whole: every row that exists now, and a row the
--              reconcile's batches moved to a newer version. The startup reconcile reads those one entry at a time
--              (its batches never load a body), and a later revision makes it read every row again, with no migration.
--
-- The nullable column is a metadata-only change. The index reads one small table (a few thousand rows) under a share
-- lock. Fail fast instead of queueing every request behind a lock (as 0002 to 0007 do). No GRANT: the table's grants
-- cover the new column, and create-project.sql's default privileges the index.

SET LOCAL lock_timeout = '5s';

ALTER TABLE catalog_entries ADD COLUMN read_rev smallint;

CREATE INDEX catalog_entries_facets_idx ON catalog_entries USING gin (facets jsonb_path_ops);
