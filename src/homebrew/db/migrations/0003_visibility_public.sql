-- Visibility `public`: listed in the public catalog, and allows everything `link` does.
-- 0001 declared the check inline on the column, so PostgreSQL named it entries_visibility_check.
ALTER TABLE entries
    DROP CONSTRAINT entries_visibility_check,
    ADD CONSTRAINT entries_visibility_check CHECK (visibility IN ('private', 'link', 'public'));
