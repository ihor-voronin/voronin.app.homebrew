-- The stage 1 schema. All timestamps are timestamptz (UTC).
--
-- No GRANT here: create-project.sql sets default privileges for the owner role, so every table
-- created below gives homebrew_app SELECT, INSERT, UPDATE, DELETE and nothing else (no DDL).

CREATE TABLE users (
    sub        text PRIMARY KEY,
    name       text NOT NULL,
    picture    text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash bytea PRIMARY KEY,
    sub        text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
    sid        text,
    id_token   text NOT NULL,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sessions_sid_idx ON sessions (sid);
CREATE INDEX sessions_sub_idx ON sessions (sub);

CREATE TABLE entries (
    id             text PRIMARY KEY,
    author_sub     text NOT NULL REFERENCES users (sub),
    category       text NOT NULL CHECK (category IN (
                       'class', 'subclass', 'species', 'background',
                       'feat', 'optionalfeature', 'spell', 'item')),
    visibility     text NOT NULL DEFAULT 'link' CHECK (visibility IN ('private', 'link')),
    show_author    boolean NOT NULL DEFAULT true,
    draft          jsonb NOT NULL,
    draft_rev      integer NOT NULL DEFAULT 1,
    latest_version integer NOT NULL DEFAULT 0,
    forked_from    text,
    archived_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX entries_author_sub_idx ON entries (author_sub);

CREATE TABLE entry_versions (
    entry_id     text NOT NULL REFERENCES entries (id),
    n            integer NOT NULL,
    compendium   jsonb NOT NULL,
    mechanics    jsonb,
    hash         text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    card_png     bytea,
    PRIMARY KEY (entry_id, n)
);

CREATE TABLE library_saves (
    sub      text NOT NULL REFERENCES users (sub) ON DELETE CASCADE,
    entry_id text NOT NULL REFERENCES entries (id),
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sub, entry_id)
);
