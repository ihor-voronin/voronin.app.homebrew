-- The catalog row knows the game system of an open material, so a result can say «Інша система: Advanced 5th Edition»
-- or «Правила 2024» without a join: Open5e's key (`5e-2014`, `a5e`, `5e-2024`...), NULL for a user's entry. It is
-- filled from entry_sources by the app (every refresh, and the startup reconcile for the rows that exist already).
--
-- A nullable column without a default: a metadata-only change, the lock is short either way; fail fast instead of
-- queueing every request behind it (as 0002 to 0005 do). No GRANT: the table's grants cover a new column.

SET LOCAL lock_timeout = '5s';

ALTER TABLE catalog_entries ADD COLUMN game_system text CHECK (game_system IS NULL OR game_system <> '');
