-- The public catalog's read model (homebrew.catalog): one row per public, published, not archived entry, written by
-- the app from the latest published version (never the draft).
--
--   search_text    lowercased `name_uk || ' ' || name_en`, apostrophes (ʼ ’) as ASCII ': trigram and ILIKE search.
--   search_lemmas  written by the app: setweight(to_tsvector('simple', <the names' Ukrainian lemmas>), 'A') ||
--                  setweight(to_tsvector('english', name_en), 'B'). The lemmas come from pymorphy3 in the app, so
--                  the server needs no Ukrainian dictionary.
--   facets         small: spell {level, school}, item {rarity, type}, others {}.
--
-- pg_trgm is a trusted extension: the owner role (this migration's runner) may create it. The FK to entries takes a
-- short lock on entries: fail fast instead of queueing every request behind it (as 0002/0003 do).
-- No GRANT: create-project.sql's default privileges give homebrew_app SELECT/INSERT/UPDATE/DELETE (as in 0001).

SET LOCAL lock_timeout = '5s';

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE catalog_entries (
    entry_id       text PRIMARY KEY REFERENCES entries (id),
    category       text NOT NULL,
    name_uk        text NOT NULL,
    name_en        text,
    facets         jsonb NOT NULL DEFAULT '{}',
    author_sub     text NOT NULL,
    show_author    boolean NOT NULL,
    latest_version integer NOT NULL CHECK (latest_version >= 1),
    published_at   timestamptz NOT NULL,
    search_text    text NOT NULL,
    search_lemmas  tsvector NOT NULL,
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX catalog_entries_lemmas_idx ON catalog_entries USING gin (search_lemmas);
CREATE INDEX catalog_entries_text_trgm_idx ON catalog_entries USING gin (search_text gin_trgm_ops);
-- Newest first, with or without a kind (and the sitemap).
CREATE INDEX catalog_entries_category_published_idx ON catalog_entries (category, published_at DESC, entry_id DESC);
CREATE INDEX catalog_entries_published_idx ON catalog_entries (published_at DESC, entry_id DESC);
CREATE INDEX catalog_entries_author_sub_idx ON catalog_entries (author_sub);
