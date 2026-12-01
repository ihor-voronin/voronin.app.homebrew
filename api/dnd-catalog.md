# dnd catalog: homebrew.voronin.app → dnd.voronin.app

What homebrew serves dnd for picking homebrew species and subclasses. homebrew owns this description; dnd pins
it. The record shapes inside (`compendium`, `mechanics`) are dnd's contract, pinned in this repo's `contract/`.

Files:

- `catalog.schema.json`: the list answer.
- `entry.schema.json`: the record answer.
- `fixtures/catalog-species.json`: a real answer of `GET /api/v1/dnd/catalog?kind=species`. A test builds these
  entries, compares the endpoint's answer with this file and checks the file against the schema.

## Auth

Both endpoints read `Authorization: Bearer <JWT>`, signed as for `GET /api/v1/library`: Ed25519 (`EdDSA`) by dnd's
JWKS key, `iss` `https://dnd.voronin.app`, `aud` `https://homebrew.voronin.app`, `scope` containing `library:read`,
`exp` within the token lifetime.

- dnd signs catalog calls with the service subject **`sub = "dnd-catalog"`** (no player).
- A player's token works too and reads the same thing.

Either way only **public** entries are served, even the caller's own private or link entries. Cookies are never
read. A missing or invalid token gets `401` (`code: unauthorized`, `WWW-Authenticate: Bearer`). If dnd's keys
cannot be fetched, the answer is `503` (`code: unavailable`, `Retry-After: 60`).

## List: `GET /api/v1/dnd/catalog`

| param   | required         | value                                                                                                        |
|---------|------------------|--------------------------------------------------------------------------------------------------------------|
| `kind`  | yes              | `species` (base species and subspecies together) or `subclass`                                               |
| `class` | for `subclass`   | dnd's class key (`fighter`, lowercase `[a-z][a-z0-9_-]*`) or a homebrew class id `homebrew/class/hb-…`       |

Answer `200`, `{"entries": [item, ...]}`, sorted by `id` (`catalog.schema.json`). It contains the species, or the
subclasses of that class, that meet all of these:

- public, with a published version, and not archived;
- latest version built in the current format (`compendium.data.homebrew.format == 2`). Older entries come back
  once their author publishes again.
- on a homebrew parent (`subrace_of: "homebrew/species/hb-…"`, `class: "homebrew/class/hb-…"`), listed only
  while that parent is public, published and not archived too. dnd's own parents (keys) always pass.

An item has names and the parent only. There is no text and no mechanics; fetch the record for those.

```json
{"id": "hb-…", "category": "species|subclass", "version": 3, "name_uk": "…", "name_en": "…",
 "class": "fighter",                              // subclass only
 "subrace_of": "halfling | homebrew/species/hb-…", // subspecies only (absent for a base species)
 "game_system": "5e-2014 | a5e | … | null",       // null: a user's entry (read as 5e-2014)
 "source": {credit}, "based_on": {credit}}        // only where there is one
```

`source` appears on an open material, and `based_on` on a user's fork of one. A credit is `{document_key,
document_title, publisher, authors, game_system, license, url}`, all strings (`authors` is one string, not a
list); `document_key` anchors `https://homebrew.voronin.app/licenses`.

Caching: `ETag` and `Cache-Control: private, no-cache`. Send `If-None-Match` to get `304` with no body while the
list is unchanged. The tag is the SHA-256 of the sorted `<id>@<version>` list plus credit marks, like the
library's.

Errors: `422` `application/problem+json`, `code: invalid`, with `problems: [{"path": "kind" | "class", "message":
"…"}]`. You get it for:

- an unknown or missing `kind`;
- `subclass` without `class`, or with a malformed `class`;
- `class` given with `species`.

A well-formed `class` nobody uses is an empty list, not an error.

## Record: `GET /api/v1/dnd/entries/{id}?version=<n>`

`version` is required, an integer ≥ 1. The answer is `200` with exactly an item of `GET /api/v1/library`
(`entry.schema.json`):

```json
{"id": "hb-…", "category": "…", "version": 2, "compendium": {…}, "mechanics": {…} | null,
 "source": {credit}, "based_on": {credit}}  // credits only where there is one
```

- **Any** category of a public entry is served. That covers species and subclasses picked from the list,
  subspecies' homebrew parents, and the homebrew spells named by subclass spell refs
  (`data.subclass_spells…{"homebrew": "hb-…"}`).
- **Every** published version is served, not only the latest, while the entry is public. So a pinned pick and a
  subspecies' `data.homebrew.parent_version` stay readable after the author publishes again.
- `Cache-Control: public, max-age=31536000, immutable`. A version never changes.

Errors:

- `404` (`code: not_found`): the entry is unknown, not public now (private, link-only), archived (withdrawn), or
  has no such version. dnd asks the player to pick again. A version that was readable can turn 404 later, when the
  entry stops being public. Only a 200 is immutable.
- `422` (`code: invalid`): `version` is missing, not an integer, or < 1.

## Problem codes elsewhere that dnd may meet

All codes are snake_case. These come from homebrew's editor, not from the two endpoints above; they are listed so
dnd's texts and links can match. Every problem body is RFC 9457 `{type, status, title, detail, instance, code,
…}`.

- **Publish** (`POST /api/v1/entries/{id}/publish`) of a public species or subclass:
  - `409` `code: name_taken`, with `problems: [{path: "name_uk" | "name_en", message, code: "name_taken"}]`,
    `name` (the taken name) and `clash` (`"dnd"` or the id of the public homebrew entry with that name).
  - `422` `code: invalid`, with `problems` items that carry `code: "parent_not_public"` (path `data.subrace_of`
    / `data.class`) or `code: "subclass_spell_unavailable"` (path `data.subclass_spells.by_level.<level>`).
- **Sharing → public** (`PUT /api/v1/entries/{id}/sharing`):
  - `409` `code: name_taken` (as above);
  - `409` `code: parent_not_public`, with `problems: [{path, message, code: "parent_not_public"}]`.
