-- The catalog filters by an author's public handle (plan 2026-12-02-catalog-facets, decision D3): `?author=<handle>`,
-- never the raw `sub`. The handle is the app's `catalog/domain/authors.py` `author_handle`: 'a' and the first 10
-- characters of the base32 (RFC 4648, lower case) of sha256('homebrew-author:' || sub). An integration test keeps
-- this function equal to it.
--
--   catalog_author_handle(sub)  that handle in SQL: the first 8 bytes of the hash as 64 bits, 10 groups of 5 bits,
--                               each a letter of the base32 alphabet. Immutable (the same text, the same bytes: the
--                               database is UTF8), so a generated column may use it.
--   author_handle               generated from the row's own `author_sub` and `show_author`, so it follows every
--                               write (the upsert takes both from `entries`), a hidden name (NULL: a hidden author
--                               is never found, nor stored) and an account merge (`reassign`), with no app code.
--                               Stored, so it has an index: the filter is one index lookup, no hashing per request.
--
-- Adding a stored generated column rewrites the table: one small table (a few thousand rows), under its exclusive
-- lock for well under a second. Fail fast instead of queueing every request behind it (as 0002 to 0008 do). No
-- GRANT: functions are executable by PUBLIC, the table's grants cover the new column, and create-project.sql's
-- default privileges the index.

SET LOCAL lock_timeout = '5s';

CREATE FUNCTION catalog_author_handle(sub text) RETURNS text
    LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
BEGIN ATOMIC
    SELECT 'a' || string_agg(
        substr('abcdefghijklmnopqrstuvwxyz234567', substring(h.bits FROM 5 * i + 1 FOR 5)::integer + 1, 1), ''
        ORDER BY i
    )
    FROM (
        SELECT ('x' || encode(substr(sha256(convert_to('homebrew-author:' || sub, 'UTF8')), 1, 8), 'hex'))::bit(64)
    ) AS h (bits), generate_series(0, 9) AS i;
END;

ALTER TABLE catalog_entries ADD COLUMN author_handle text
    GENERATED ALWAYS AS (CASE WHEN show_author THEN catalog_author_handle(author_sub) END) STORED;

CREATE INDEX catalog_entries_author_handle_idx ON catalog_entries (author_handle) WHERE author_handle IS NOT NULL;
