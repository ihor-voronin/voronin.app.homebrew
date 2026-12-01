# dnd-sheet integration

How dnd.voronin.app (dnd-sheet) reads a player's homebrew from homebrew.voronin.app. Server to server only: the
browser never calls these routes, and homebrew never calls dnd-sheet except to fetch its public keys.

## Authentication: a short JWT signed by dnd-sheet

Every request carries `Authorization: Bearer <jwt>`. Cookies are ignored on these routes.

dnd-sheet signs the token itself with an Ed25519 key and publishes the public key(s) as a JWKS. homebrew reads
them from `HOMEBREW_DND_JWKS_URL` (production: `http://dndsheet-app:8000/.well-known/jwks.json`).

| Part | Value |
|---|---|
| header `alg` | `EdDSA` (anything else, `none` and HS* included, is refused) |
| header `kid` | required; must match exactly one key of the JWKS |
| `iss` | `https://dnd.voronin.app` |
| `aud` | `https://homebrew.voronin.app` (a single string, not a list) |
| `sub` | the player's id.voronin.app `sub` (the same `sub` homebrew knows the player by) |
| `scope` | space-separated string containing `library:read` |
| `iat`, `exp` | required, numeric (seconds since the epoch); `0 < exp − iat ≤ 60` |
| `nbf` | optional; if present, numeric and not more than 30 s ahead of homebrew's clock |

Clocks: 30 s of skew is allowed (`iat` and `nbf` up to 30 s ahead, `exp` up to 30 s behind homebrew's clock). Sign
a fresh token per request (or per minute).

JWKS: Ed25519 keys only (`kty: OKP`, `crv: Ed25519`; `use`, if present, `sig`; `alg`, if present, `EdDSA`), each
with a unique `kid`, at most 64 KB, served directly at the URL (homebrew uses no proxy and follows no redirect).
homebrew caches the keys; a token with an unknown `kid` makes it refetch the JWKS, at most once a minute. To rotate:
publish the new key next to the old one, wait a minute, then sign with the new `kid`.

Errors (`application/problem+json`, RFC 9457, with a machine `code`):

- `401` `code: "unauthorized"` with `WWW-Authenticate: Bearer`: no bearer token, or any check above failed. The
  answer is the same for every failure; homebrew logs which check failed.
- `503` `code: "unavailable"` with `Retry-After: 60`: homebrew cannot verify the token right now —
  `HOMEBREW_DND_JWKS_URL` is not set, the JWKS has never been fetched, or the latest fetch failed and the token's
  `kid` is not among the keys already known (it might be a rotated key). This lasts until a fetch succeeds (retried
  at most once a minute); tokens signed with a known key keep working meanwhile.
- `422` `code: "invalid"` with `problems`: more than 200 ids (below).

A valid token for a `sub` homebrew has never seen is not an error: it gets an empty library.

## `GET /api/v1/library`

The player's library: every entry they created and every entry they saved, that is available now, each at its
latest published version.

```json
{
  "entries": [
    {
      "id": "hb-abcdefghij",
      "category": "spell",
      "version": 3,
      "compendium": { "id": "homebrew/spell/hb-abcdefghij", "license": "homebrew", "...": "..." },
      "mechanics": null
    }
  ]
}
```

- `category`: `class`, `subclass`, `species`, `background`, `feat`, `optionalfeature`, `spell`, `item`.
- `compendium`: a `compendium-entry/1` record of dnd-sheet's `contract/` (copied here at commit `ce81d2c`):
  `source_id: "homebrew"`, `edition: "2014"`, `license: "homebrew"`, `status: "verified"`,
  `url: "https://homebrew.voronin.app/e/<id>"`, `page: null`, `text_en` = `text_uk` = the author's text.
- `mechanics`: the mechanics record for `class`, `species`, `background` (`source_id: "homebrew"`,
  `edition: "classic"`, `srd: false`, `basic_rules: false`); `null` for the other categories.
- Left out: entries with nothing published; the player's own archived (deleted) entries; a saved entry of another
  author that turned `private` or was archived. A character that already took a version keeps working from
  dnd-sheet's own copy of it.

Caching: the response has `ETag` and `Cache-Control: private, no-cache`. Send the last `ETag` back as
`If-None-Match`; an unchanged library answers `304` with an empty body. The tag is the quoted SHA-256 hex of the
sorted `<id>@<n>` list of the entries; versions never change once published, so the same tag means the same body.
Treat it as opaque.

## `GET /api/v1/versions/latest?ids=hb-…,hb-…`

The latest version number of the given entries, to tell a player an update exists.

```json
{ "hb-abcdefghij": 4, "hb-klmnopqrst": 1 }
```

- At most 200 comma-separated ids; more → `422` `code: "invalid"`. Duplicates and empty items are ignored; a
  missing or empty `ids` gives `{}`.
- Listed: entries the token's `sub` may read — its own, or ones shared by link (archived ones too: they keep their
  last number). Left out, all alike: unknown ids, malformed ids, entries with nothing published, and private
  entries of other authors (so nothing leaks about them).
- `Cache-Control: no-store`.

## Keys and records on dnd-sheet's side

- A version is `<entry id>@<n>` (`n` from 1, consecutive, immutable once published). In a character, dnd-sheet
  keys what it took from homebrew as `hb:<entry id>@<n>`, e.g. `hb:hb-abcdefghij@3`.
- Records carry `license: "homebrew"` (and `source_id: "homebrew"`): keep them out of `/kb`, sitemaps and search,
  and use their `data` fields only for `license: "homebrew"` records; show `text_uk` as Markdown.
- Homebrew-only data with no key in dnd-sheet's formats lives under `data.homebrew` of the compendium record, never
  as new top-level keys. The agreed shape (dnd-sheet's `contract/compendium-format.json` → `homebrew`, pinned in
  `contract/`; do not change it without telling homebrew's owner first). Format 2, what the builder writes for
  class, subclass and species records:

  ```json
  {
    "data": {
      "homebrew": {
        "format": 2,
        "features": [
          { "name": "Попелясте благословення", "level": 1, "text": "Ви отримуєте володіння важкими обладунками." },
          { "name": "Божественний канал: Попіл", "level": 2, "text": "Дією ви…", "uses": "proficiency_bonus", "per": "long" }
        ]
      }
    }
  }
  ```

  Every feature is listed, with its own Markdown `text`; `uses` and `per` come together or not at all: `uses` an int
  ≥ 1 or `"proficiency_bonus"` / `"<str|dex|con|int|wis|cha>_mod"` (dnd applies at least 1), `per` `"short"` or
  `"long"`; the list may be empty. A subclass may have `data.subclass_spells = {mode: "prepared" | "expanded",
  by_level: {"1": [{"name_en": "Bless"} | {"homebrew": "hb-…"}, …]}}`: a `homebrew` ref is always a published, public
  spell when the subclass is published. A species always has `data.subrace_of` (null, a dnd species key such as
  `halfling`, or `homebrew/species/hb-…`) and the same `mechanics.subrace_of`; a subspecies is built merged with its
  parent as dnd's `merge_standard` merges (`ability_fixed` with the parent's, `own_ability_fixed` its own, lists
  joined, counts added, the larger darkvision, the parent's size, speed and choices where it has none), its `data`
  with the merged size, speed and `ability_increases`, and `data.homebrew.parent_version` the version of a homebrew
  parent it was merged with. A homebrew parent is a base species (its own `subrace_of` null). Without its parent (unknown, archived, unpublished, another's not public) it is not
  published. Format 1 (no `format`, versions built before wave 2, and dnd reads both):
  only the features with uses, `{"name", "level", "uses": {"count", "per"}}`, `data.homebrew` absent when there are
  none. The other categories have no `data.homebrew`.
