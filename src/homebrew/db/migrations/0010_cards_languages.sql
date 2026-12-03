-- «Мови» on the cards of species (subspecies included) and backgrounds (`cards/domain/facts.py`): every PNG stored
-- for a version of one was drawn without that line, and a stored card is dropped only on an event. Forget them: each
-- is drawn again, with «Мови», on its first request (`CardService.card`). A shared card's HTTP cache is an hour.
--
-- Data only, no schema change: row locks on the few versions that have a stored card (cards of imported entries are
-- drawn on first request, so most have none). Fail fast instead of queueing behind a lock (as 0002 to 0009 do).
-- A card the previous release draws between this migration and the new release's start lacks the line until the
-- entry's next event; the README says how to drop them again.

SET LOCAL lock_timeout = '5s';

UPDATE entry_versions AS v
SET card_png = NULL
FROM entries AS e
WHERE e.id = v.entry_id
  AND e.category IN ('species', 'background')
  AND v.card_png IS NOT NULL;
