-- The catalog searches descriptions too and sorts by how many players hold an entry (owner decisions 5 and 14,
-- spec 2026-12-02-granted-effects §5.2, §5.4).
--
--   text_lemmas    written by the app: strip(to_tsvector('simple', <the Ukrainian lemmas of the latest published
--                  version's `text_uk`>)), searched only when the visitor asks (`in_text=1`). NULL until the app has
--                  read the text: the rows that exist already, and a row the bulk reconcile moved to a newer version;
--                  the startup reconcile fills them one entry at a time (the bulk list never loads a description).
--   library_count  how many players' libraries hold the entry now (`library_saves` rows of anyone but its author),
--                  written by the app on every save, unsave, refresh and reconcile. The API shows it only from 5 up.
--
-- `library_saves (entry_id)`: the per-entry recount of a save or unsave reads it (its key starts with `sub`).
--
-- New columns: a nullable one and a NOT NULL with a constant default are metadata-only changes. The indexes take a
-- short lock on two small tables: fail fast instead of queueing every request behind them (as 0002 to 0006 do).
-- No GRANT: the tables' grants cover the new columns, and create-project.sql's default privileges the indexes.

SET LOCAL lock_timeout = '5s';

ALTER TABLE catalog_entries ADD COLUMN text_lemmas tsvector;
ALTER TABLE catalog_entries ADD COLUMN library_count integer NOT NULL DEFAULT 0 CHECK (library_count >= 0);

CREATE INDEX catalog_entries_text_lemmas_idx ON catalog_entries USING gin (text_lemmas);
-- «Найчастіше додають»: most held first, ties newest first.
CREATE INDEX catalog_entries_popular_idx ON catalog_entries (library_count DESC, published_at DESC, entry_id DESC);
CREATE INDEX library_saves_entry_id_idx ON library_saves (entry_id);
