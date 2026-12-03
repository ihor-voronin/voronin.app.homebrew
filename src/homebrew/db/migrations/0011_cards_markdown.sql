-- The PNG card draws the author's bold runs in the bold font and a table as a line per row (`cards/infrastructure/
-- markdown_text.py`): every PNG stored for a version whose text has `**`, `__` or a line starting with `|` was drawn
-- with the raw markers or rows. Forget them: each is drawn again on its first request (`CardService.card`). A shared
-- card's HTTP cache is an hour.
--
-- Data only, no schema change: row locks on the versions that have a stored card (cards of imported entries are drawn
-- on first request, so most have none). Fail fast instead of queueing behind a lock (as 0002 to 0010 do). A card the
-- previous release draws between this migration and the new release's start keeps the raw markers until the entry's
-- next event; the README says how to drop them again.

SET LOCAL lock_timeout = '5s';

UPDATE entry_versions
SET card_png = NULL
WHERE card_png IS NOT NULL
  AND (
    strpos(compendium ->> 'text_uk', '**') > 0
    OR strpos(compendium ->> 'text_uk', '__') > 0
    OR compendium ->> 'text_uk' ~ '(^|\n)[ \t]*\|'
  );
