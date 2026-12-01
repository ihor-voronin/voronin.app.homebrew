"""HTTP of the authoring context: entries, drafts, publishing, sharing, versions and the author's own list.

The signed-in user comes from `SESSION_COOKIE` and `AuthService.require` (identity's application layer; its api
module may not be imported from here). The domain errors become problem+json in `errors.py`.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from homebrew.authoring.api.schemas import CreateEntry, SaveDraft, Sharing
from homebrew.authoring.application.service import AuthoringService
from homebrew.authoring.domain.build import CATEGORIES, SPECIES_FIELDS, slot_tables
from homebrew.authoring.domain.dnd_reference import dnd_names, dnd_species, dnd_species_keys, dnd_spells
from homebrew.authoring.domain.draft import Draft
from homebrew.authoring.domain.effect_labels import reference_keys
from homebrew.authoring.domain.entry import EntrySource, HomebrewEntry, Visibility, source_json
from homebrew.authoring.domain.errors import NotFound
from homebrew.identity.application.auth import SESSION_COOKIE, AuthService, CurrentUser
from homebrew.web.problem import problem

router = APIRouter(prefix="/api/v1", tags=["authoring"])

#: Version numbers are consecutive from 1; anything outside this is as missing as an unpublished one (and must not
#: reach the database, where a huge number is an integer overflow).
MAX_VERSION = 1_000_000
NO_STORE = {"Cache-Control": "no-store"}
IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}
PRIVATE = {"Cache-Control": "private, no-store"}
#: The slot tables change only with a deploy.
HOURLY = {"Cache-Control": "public, max-age=3600"}
#: dnd's pinned reference changes only with a deploy that re-pins it.
DAILY = {"Cache-Control": "public, max-age=86400"}
#: The numbers of a dnd species the editor shows under a subspecies (what the builder merges), without the builder's
#: own `own_ability_fixed`.
REFERENCE_SPECIES_FIELDS = tuple(key for key in SPECIES_FIELDS if key != "own_ability_fixed")


def _service(request: Request) -> AuthoringService:
    return request.app.state.authoring


def _auth(request: Request) -> AuthService:
    return request.app.state.auth


def current_user(request: Request) -> CurrentUser:
    return _auth(request).require(request.cookies.get(SESSION_COOKIE))


def viewer_sub(request: Request) -> str | None:
    """The signed-in user's `sub`, or `None` for an anonymous reader (entry pages are public by link)."""
    user = _auth(request).current(request.cookies.get(SESSION_COOKIE))
    return None if user is None else user.sub


def _invalid(request: Request, path: str, message: str) -> JSONResponse:
    return problem(
        422,
        "Некоректні дані",
        "Перевірте виділене й спробуйте ще раз.",
        "invalid",
        request,
        problems=[{"path": path, "message": message}],
    )


# --- writes --------------------------------------------------------------------------


@router.post("/entries", status_code=201)
def create_entry(
    body: CreateEntry,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    if body.category not in CATEGORIES:
        return _invalid(request, "category", f"Категорія має бути однією з: {', '.join(CATEGORIES)}")
    try:
        draft = Draft.from_json(body.draft)
    except ValueError as error:
        return _invalid(request, "draft", str(error))
    entry = _service(request).create(user.sub, body.category, draft)
    response.headers.update(NO_STORE)
    return {"id": entry.id, "draft_rev": entry.draft_rev}


@router.get("/entries/{entry_id}/draft")
def get_draft(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    entry = _service(request).draft_of(user.sub, entry_id)
    response.headers.update(NO_STORE)
    return {
        "category": entry.category,
        "draft": entry.draft.to_json(),
        "draft_rev": entry.draft_rev,
        "latest_version": entry.latest_version,
        "visibility": entry.visibility.value,
        "show_author": entry.show_author,
    }


@router.put("/entries/{entry_id}/draft")
def save_draft(
    entry_id: str,
    body: SaveDraft,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    try:
        draft = Draft.from_json(body.draft)
    except ValueError as error:
        return _invalid(request, "draft", str(error))
    rev = _service(request).edit(user.sub, entry_id, draft, body.draft_rev)
    response.headers.update(NO_STORE)
    return {"draft_rev": rev}


@router.post("/entries/{entry_id}/publish")
def publish(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Any:
    result = _service(request).publish(user.sub, entry_id)
    if result.problems:
        return problem(
            422,
            "Запис ще не можна опублікувати",
            "Виправте відмічені поля й опублікуйте ще раз.",
            "invalid",
            request,
            problems=[
                {"path": item.path, "message": item.message_uk, **({"code": item.code} if item.code else {})}
                for item in result.problems
            ],
        )
    response.headers.update(NO_STORE)
    return {"n": result.n, "changed": result.changed}


@router.put("/entries/{entry_id}/sharing")
def set_sharing(
    entry_id: str,
    body: Sharing,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    _service(request).set_sharing(user.sub, entry_id, Visibility(body.visibility), body.show_author)
    response.headers.update(NO_STORE)
    return {"visibility": body.visibility, "show_author": body.show_author}


@router.post("/entries/{entry_id}/fork", status_code=201)
def fork(
    entry_id: str,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> dict:
    entry = _service(request).fork(user.sub, entry_id)
    response.headers.update(NO_STORE)
    return {"id": entry.id, "draft_rev": entry.draft_rev}


@router.delete("/entries/{entry_id}", status_code=204)
def archive(
    entry_id: str,
    request: Request,
    user: CurrentUser = Depends(current_user),  # noqa: B008
) -> Response:
    _service(request).archive(user.sub, entry_id)
    return Response(status_code=204, headers=NO_STORE)


# --- reads ---------------------------------------------------------------------------


@router.get("/entries/{entry_id}")
def get_entry(
    entry_id: str,
    request: Request,
    response: Response,
    sub: str | None = Depends(viewer_sub),
) -> dict:
    service = _service(request)
    entry = service.readable(sub, entry_id)
    response.headers.update(NO_STORE)
    body: dict[str, Any] = {
        "id": entry.id,
        "category": entry.category,
        "author": _author(request, entry),
        "visibility": entry.visibility.value,
        "latest_version": entry.latest_version,
        "versions": list(range(1, entry.latest_version + 1)),
        "source": _source(service.source_of(entry.id)),
        "based_on": _source(service.based_on(entry.id)),
    }
    if sub == entry.author_sub:
        body["show_author"] = entry.show_author
    return body


def _author(request: Request, entry: HomebrewEntry) -> dict | None:
    if not entry.show_author:
        return None
    author = _auth(request).user(entry.author_sub)
    return None if author is None else {"name": author.name, "picture": author.picture}


def _source(source: EntrySource | None) -> dict | None:
    """Provenance as the card shows it: `source` of an open material, `based_on` of a fork of one (`null` when
    there is none). The `document_key` anchors `/licenses`; the `source_key` stays internal."""
    return None if source is None else source_json(source)


@router.get("/entries/{entry_id}/versions/{n}")
def get_version(
    entry_id: str,
    n: int,
    request: Request,
    response: Response,
    sub: str | None = Depends(viewer_sub),
) -> dict:
    if not 1 <= n <= MAX_VERSION:
        raise NotFound(f"{entry_id}@{n}")
    entry, version = _service(request).published_version(sub, entry_id, n)
    response.headers.update(IMMUTABLE if entry.visibility.shared else PRIVATE)
    return {"compendium": version.compendium, "mechanics": version.mechanics}


@router.get("/mine")
def mine(request: Request, response: Response, user: CurrentUser = Depends(current_user)) -> dict:  # noqa: B008
    response.headers.update(NO_STORE)
    return {
        "entries": [
            {
                "id": row.entry.id,
                "category": row.entry.category,
                "name_uk": row.entry.name_uk,
                "visibility": row.entry.visibility.value,
                "show_author": row.entry.show_author,
                "latest_version": row.entry.latest_version,
                "draft_rev": row.entry.draft_rev,
                "state": row.state,
            }
            for row in _service(request).mine(user.sub)
        ]
    }


# --- reference data ------------------------------------------------------------------


@router.get("/meta/slot-tables")
def get_slot_tables(response: Response) -> dict:
    """The slot tables the builder puts into a class record (`slot_tables.json`), so the editor shows the same
    numbers: `spell_slots` by `full`/`1/2`/`1/3` (20 rows of 9), `pact_slots` by `pact` (20 rows of [slots, level])."""
    response.headers.update(HOURLY)
    return slot_tables()


@router.get("/reference/spells")
def get_reference_spells(response: Response) -> list[dict]:
    """dnd's spells as a subclass spell names them (`{"name_en": …}`), with dnd's Ukrainian name where it has one:
    the editor's spell picker. dnd's open reference names: no session needed."""
    response.headers.update(DAILY)
    return [{"name_uk": name_uk, "name_en": name_en} for name_uk, name_en in dnd_spells()]


@router.get("/reference/species")
def get_reference_species(response: Response) -> list[dict]:
    """dnd's species a subspecies can name as its parent (`data.subrace_of`: the key), with the numbers the builder
    merges into the subspecies (`REFERENCE_SPECIES_FIELDS`): the editor shows them read-only beside the subspecies'
    own. `name_uk` is dnd's shown Ukrainian name, null where dnd has none."""
    response.headers.update(DAILY)
    shown = {name_en: name_uk for name_uk, name_en in dnd_names("species")}
    found = []
    for key in dnd_species_keys():
        record = dnd_species(key) or {}
        name_en = record.get("name_en")
        numbers = {field: record.get(field) for field in REFERENCE_SPECIES_FIELDS}
        found.append({"key": key, "name_uk": shown.get(name_en), "name_en": name_en, **numbers})
    return found


@router.get("/reference/keys")
def get_reference_keys(request: Request, response: Response) -> dict:
    """The keys an effect may name, from the pinned effects schema, each with its Ukrainian label as dnd-sheet names
    it: `{abilities, skills, damage_types, conditions, senses, movements, armor, weapons, tools, languages,
    note_places, bonus_targets, advantage_targets: [{key, label}], item_base: {armor, shield, weapon, ammunition:
    [{key, label}]}}`. The editor's pickers; no session needed."""
    response.headers.update(DAILY)
    return reference_keys(_service(request).effect_keys())
