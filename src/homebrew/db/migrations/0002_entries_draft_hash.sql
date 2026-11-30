-- The hash of what publishing an entry's draft now would build, kept with every draft write, so the list paths
-- (/mine, the library) read a row's state without loading the draft.
--
--   NULL  not known yet (rows written before this migration): the app computes it once, on the first list that
--         needs it, and stores it;
--   ''    the draft does not build (incomplete): it cannot equal a version's hash;
--   else  the SHA-256 hex of the built records (`content_hash`), comparable with `entry_versions.hash`.
--
-- The stored hash is what the builder and the contract files of the release that saved it produce. A release that
-- changes what a draft builds to must ship a migration `UPDATE entries SET draft_hash = NULL`, so every row is
-- hashed again lazily (otherwise /mine keeps saying `published` where publishing would make a new version).
--
-- Nullable with no default: a catalog-only change (no table rewrite, no data rewritten). The short lock timeout
-- makes a deploy fail fast instead of queueing every request behind the ACCESS EXCLUSIVE lock.
-- No GRANT: homebrew_app's table-level SELECT/INSERT/UPDATE (default privileges) covers a new column.

SET LOCAL lock_timeout = '5s';

ALTER TABLE entries ADD COLUMN draft_hash text;
