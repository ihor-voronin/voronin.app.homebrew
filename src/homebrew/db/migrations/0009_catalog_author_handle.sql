-- The catalog filters by an author's public handle (plan 2026-12-02-catalog-facets, decision D3 as re-ruled):
-- `?author=<handle>`, never the raw `sub`. A handle is a random token the app makes (`catalog/domain/authors.py`
-- `new_handle`: 'a' and 10 base32 letters), not a hash of the sub (id's subs are guessable, a hash could be reversed).
--
--   catalog_author_handles  one handle per author, kept for good once made. The app adds it in the catalog upsert
--                           (`INSERT … ON CONFLICT DO NOTHING`) the first time a row of the author that shows the
--                           author is written, and for the target of an account merge (`reassign`). A row of an author
--                           who later hides their name stays, never shown. `handle` is UNIQUE: its index resolves
--                           `?author=` to the sub, then `catalog_entries_author_sub_idx` (0004) finds the rows.
--
-- The rows that exist now get their handles from the startup reconcile, whose batches upsert every row. A new small
-- table: no lock on anything else. No GRANT: create-project.sql's default privileges give homebrew_app
-- SELECT/INSERT/UPDATE/DELETE (as in 0001).

CREATE TABLE catalog_author_handles (
    sub    text PRIMARY KEY,
    handle text NOT NULL UNIQUE CHECK (handle ~ '^a[a-z2-7]{10}$')
);
