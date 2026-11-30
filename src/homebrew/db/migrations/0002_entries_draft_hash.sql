-- The hash of what publishing an entry's draft now would build, kept with every draft write, so the list paths
-- (/mine, the library) read a row's state without loading the draft.
--
--   draft_hash        NULL: not known; '': the draft does not build (incomplete: it cannot equal a version's hash);
--                     else the SHA-256 hex of the built records (`content_hash`), comparable with
--                     `entry_versions.hash`.
--   draft_hash_rev    the `draft_rev` the hash was computed for.
--   draft_hash_build  the build key of the release that computed it: SHA-256 of the contract files and of the code
--                     that builds and checks a draft (`homebrew.authoring.application.build_key`).
--
-- A stored hash counts only while both still match: `draft_hash_rev = draft_rev` (a draft saved by code that does
-- not write the hash, such as the previous release after a rollback, invalidates it) and `draft_hash_build` is the
-- running release's key (a release that changes what drafts build to invalidates every hash). Otherwise the app
-- computes it again from that one draft, on the first list that needs it, and stores it.
--
-- Nullable with no default: catalog-only changes (no table rewrite, no data rewritten). The short lock timeout makes
-- a deploy fail fast instead of queueing every request behind the ACCESS EXCLUSIVE lock.
-- No GRANT: homebrew_app's table-level SELECT/INSERT/UPDATE (default privileges) covers new columns.

SET LOCAL lock_timeout = '5s';

ALTER TABLE entries
    ADD COLUMN draft_hash text,
    ADD COLUMN draft_hash_rev integer,
    ADD COLUMN draft_hash_build text;
