-- Open materials: entries imported from open-licensed books (Open5e documents under CC-BY-4.0, OGL 1.0a or ORC) by
-- the import command, and where each one comes from.
--
-- entry_sources: one row per imported entry (user entries have none).
--   source_key      the record in its document, as the import names it; UNIQUE: re-running an import finds the
--                   entry by it, so an entry is never imported twice.
--   document_key    Open5e's document key; document_title, publisher and authors as the card credits them.
--   game_system     Open5e's game system key (5e-2014, 5e-2024, a5e...): the card marks anything not 5e-2014.
--   license         the license the card states; url: the original (http(s), the card links it).
--   imported_at     when an import last changed the entry or this row.
-- A fork of an open material has no row: it is the user's entry. Its credit is the nearest imported ancestor's
-- row, found through entries.forked_from (the entry API's `based_on`, the card's «На основі»).
-- The import writes the entry and this row in one transaction.
--
-- The system author: entries.author_sub references users, so the author of open materials has a users row. It is
-- not an id.voronin.app account: the app refuses `system:` subs at sign-in and never merges one into an account, and
-- the name the site shows comes from the code (homebrew.shared.system_authors), not from this row.
--
-- The FK to entries takes a short lock on entries: fail fast instead of queueing every request behind it (as 0002 to
-- 0004 do). No GRANT: create-project.sql's default privileges give homebrew_app SELECT/INSERT/UPDATE/DELETE on the new
-- table (as in 0001); the integration tests prove the app role writes it.

SET LOCAL lock_timeout = '5s';

CREATE TABLE entry_sources (
    entry_id       text PRIMARY KEY REFERENCES entries (id),
    source_key     text NOT NULL UNIQUE CHECK (source_key <> ''),
    document_key   text NOT NULL CHECK (document_key <> ''),
    document_title text NOT NULL CHECK (document_title <> ''),
    publisher      text NOT NULL,
    authors        text NOT NULL,
    game_system    text NOT NULL CHECK (game_system <> ''),
    license        text NOT NULL CHECK (license IN ('CC-BY-4.0', 'OGL-1.0a', 'ORC')),
    url            text NOT NULL CHECK (url ~ '^https?://[^\s/?#]+\S*$'),
    imported_at    timestamptz NOT NULL
);

INSERT INTO users (sub, name) VALUES ('system:open-materials', 'Відкриті матеріали') ON CONFLICT (sub) DO NOTHING;
