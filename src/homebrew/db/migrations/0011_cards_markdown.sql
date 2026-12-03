-- The PNG card draws the author's markdown anew (`cards/infrastructure/markdown_text.py`): bold runs in the bold font,
-- a table as a line per row, a marker without its pair as typed. A stored PNG is a cache drawn once, and which texts
-- now draw differently is not something SQL can tell: forget every stored card. Each is drawn again on its first
-- request (`CardService.card`). A shared card's HTTP cache is an hour.
--
-- Data only, no schema change: row locks on the versions that have a stored card (cards of imported entries are drawn
-- on first request, so most have none). Fail fast instead of queueing behind a lock (as 0002 to 0010 do). A card the
-- previous release draws between this migration and the new release's start keeps the old lines until the entry's
-- next event; the README says how to drop them again.

SET LOCAL lock_timeout = '5s';

UPDATE entry_versions
SET card_png = NULL
WHERE card_png IS NOT NULL;
