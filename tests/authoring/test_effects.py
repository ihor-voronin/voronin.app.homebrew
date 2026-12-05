"""Effects (what an entry grants a character): the value objects, the builder, the contract's schema, the rules the
schema can't say, the spell refs the service checks, and the record's grants for the catalog."""

import copy
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
from authoring.fakes import FixedClock, InMemoryEntryStore, RecordingBus, at
from authoring.feature_texts import BLANK_TEXTS, NOT_BLANK_TEXTS

from homebrew.authoring.application.service import EFFECT_SPELL_UNAVAILABLE, AuthoringService
from homebrew.authoring.domain.build import build_records, dnd_parent
from homebrew.authoring.domain.completeness import completeness_problems
from homebrew.authoring.domain.draft import Draft, Feature
from homebrew.authoring.domain.effects import (
    COMMON_KEYS,
    EFFECT_INVALID,
    GRANT_KEYS,
    effects_problems,
    effects_slice,
    homebrew_spell_refs,
    parse_effects,
    record_effects,
)
from homebrew.authoring.domain.entry import EntrySource, Visibility, content_hash
from homebrew.authoring.domain.errors import ImportRejected
from homebrew.authoring.infrastructure.json_contract import JsonFormatContract, repo_contract_dir
from homebrew.authoring.infrastructure.postgres_entries import BLANK, EFFECTS_SLICE, NOT_BLANK

FIXTURES = Path(__file__).parent / "fixtures"
LIBRARY = repo_contract_dir() / "fixtures" / "homebrew" / "effects-library.json"
CONTENT = Path(__file__).parents[2] / "content" / "open5e"
ENTRY_ID = "hb-abcdefgh23"
ALICE, BOB = "sub-alice", "sub-bob"


@pytest.fixture(scope="module")
def contract() -> JsonFormatContract:
    return JsonFormatContract.load(repo_contract_dir())


def library() -> list[dict]:
    return json.loads(LIBRARY.read_text(encoding="utf-8"))["entries"]


def jsonb(value):
    """`value` with every object's keys as PostgreSQL's jsonb returns them (shorter keys first): what a stored draft
    looks like when it is read back."""
    if isinstance(value, dict):
        return {key: jsonb(value[key]) for key in sorted(value, key=lambda key: (len(key), key))}
    if isinstance(value, list):
        return [jsonb(item) for item in value]
    return value


def draft_of(record: dict) -> Draft:
    """The draft an author writes for a fixture record: the compendium's `data` (without the builder's
    `data.homebrew`), its features with their effects, the text without the features' headings; stored as jsonb."""
    compendium = record["compendium"]
    data = copy.deepcopy(compendium["data"])
    features = []
    for feature in data.pop("homebrew", {}).get("features", []):
        uses = {"count": feature["uses"], "per": feature["per"]} if "uses" in feature else None
        draft_feature = {"name": feature["name"], "level": feature["level"], "text_uk": feature["text"], "uses": uses}
        if "effects" in feature:
            draft_feature["effects"] = feature["effects"]
        features.append(draft_feature)
    text = compendium["text_uk"].split("\n\n### ")[0] if features else compendium["text_uk"]
    raw = {
        "name_uk": compendium["name_uk"],
        "name_en": compendium["name_en"],
        "text_uk": text,
        "data": data,
        "mechanics": record["mechanics"],
        "features": features,
    }
    return Draft.from_json(jsonb(raw))


def item(effects: dict | None = None, **data) -> Draft:
    raw = json.loads((FIXTURES / "item.json").read_text(encoding="utf-8"))
    raw["data"].update(data)
    if effects is not None:
        raw["data"]["effects"] = effects
    return Draft.from_json(raw)


def fixture(category: str) -> Draft:
    return Draft.from_json(json.loads((FIXTURES / f"{category}.json").read_text(encoding="utf-8")))


def block(*grants: dict, **envelope) -> dict:
    return {"format": 1, **envelope, "grants": list(grants), "coverage": "full"}


def with_feature_effects(draft: Draft, *blocks: dict | None) -> Draft:
    features = tuple(
        replace(feature, effects=None if effects is None else parse_effects(effects))
        for feature, effects in zip(draft.features, blocks, strict=False)
    )
    return replace(draft, features=features + draft.features[len(features) :])


def problems(category: str, draft: Draft, contract: JsonFormatContract) -> list[tuple[str, str | None]]:
    built = build_records(ENTRY_ID, category, draft, contract)
    assert isinstance(built, list), "expected problems, the draft built"
    return [(problem.path, problem.code) for problem in built]


SENSE = {"id": "sight", "type": "sense", "sense": "darkvision", "range": 60}
SPELL = {"id": "bolt", "type": "spell", "spell": {"name_en": "Lightning Bolt"}, "cast_level": 3}
CHARGES = {"max": 7, "recharge": {"on": "dawn", "amount": "1d6+1"}}


# --- dnd's fixture records: built from drafts, passing the contract ------------------------


@pytest.mark.parametrize("record", library(), ids=lambda record: record["compendium"]["name_en"])
def test_the_builder_makes_every_fixture_record(contract, record):
    draft = draft_of(record)

    built = build_records(record["id"], record["category"], draft, contract)

    assert not isinstance(built, list), built
    compendium, mechanics = built
    # field by field and in the same key order: the same bytes dnd's fixture has
    assert json.dumps(compendium, ensure_ascii=False) == json.dumps(record["compendium"], ensure_ascii=False)
    assert mechanics == record["mechanics"]


@pytest.mark.parametrize("record", library(), ids=lambda record: record["compendium"]["name_en"])
def test_every_fixture_record_passes_the_contract_and_the_rules(contract, record):
    draft = draft_of(record)

    assert contract.problems(record["category"], record["compendium"], record["mechanics"]) == []
    assert effects_problems(record["category"], draft.data, draft.features) == []
    assert completeness_problems(record["category"], draft) == []


def test_the_fixtures_cover_both_places_and_the_item_fields():
    records = library()
    assert {record["category"] for record in records} >= {"item", "feat", "subclass"}
    data = [record["compendium"]["data"] for record in records]
    assert any("magic_bonus" in item and "item_base" in item for item in data)
    assert any("effects" in feature for item in data for feature in item.get("homebrew", {}).get("features", []))


# --- value objects: key order, round trip ------------------------------------------------


@pytest.mark.parametrize("record", library(), ids=lambda record: record["compendium"]["name_en"])
def test_parse_effects_round_trips_in_the_contracts_order(record):
    data = record["compendium"]["data"]
    blocks = [data["effects"]] if "effects" in data else []
    blocks += [feature["effects"] for feature in data.get("homebrew", {}).get("features", []) if "effects" in feature]
    assert blocks

    for effects in blocks:
        assert parse_effects(effects).to_json() == effects
        shuffled = parse_effects(jsonb(effects)).to_json()
        assert json.dumps(shuffled, ensure_ascii=False) == json.dumps(effects, ensure_ascii=False)


def test_the_key_orders_are_the_schemas():
    schema = json.loads((repo_contract_dir() / "effects.schema.json").read_text(encoding="utf-8"))
    defs = schema["$defs"]
    assert set(GRANT_KEYS) == set(defs["grant"]["properties"]["type"]["enum"])
    for kind, keys in GRANT_KEYS.items():
        properties = list(defs[f"grant_{kind}"]["properties"])
        assert properties[: len(COMMON_KEYS)] == list(COMMON_KEYS), kind
        assert [key for key in properties if key not in COMMON_KEYS and key != "choose"] == list(keys), kind


def test_unknown_keys_and_odd_values_are_kept_for_the_schema_to_name():
    effects = {"zzz": 1, "grants": [{"type": "sense", "foo": 2, "id": "a"}, "not a grant"], "format": 1}

    assert parse_effects(effects).to_json() == effects
    assert list(parse_effects(effects).to_json()) == ["format", "grants", "zzz"]
    assert list(parse_effects(effects).to_json()["grants"][0]) == ["id", "type", "foo"]


def test_parse_effects_refuses_anything_but_an_object():
    with pytest.raises(ValueError, match="effects"):
        parse_effects([])


def test_a_feature_keeps_its_effects_and_a_feature_without_stays_as_stored():
    plain = {"name": "Стіна", "level": 3, "text_uk": "Текст.", "uses": None}
    with_effects = {**plain, "effects": block(SENSE)}

    assert Feature.from_json(plain).to_json() == plain
    assert Feature.from_json(with_effects).to_json() == with_effects
    assert Feature.from_json(with_effects).to_record()["effects"] == block(SENSE)
    with pytest.raises(ValueError, match=r"features\.effects"):
        Feature.from_json({**plain, "effects": "темний зір"})
    raw = {**fixture("subclass").to_json()}
    raw["features"] = [raw["features"][0], {**raw["features"][1], "effects": ["темний зір"]}]
    with pytest.raises(ValueError, match=r"^features\.1\.effects: "):
        Draft.from_json(raw)


# --- old entries build exactly as before (Review Focus 4) ----------------------------------

#: `content_hash` of both records, computed at c7c964b (before effects) by the same procedure.
BEFORE_EFFECTS = {
    "background.json": "ae9c8ebcc231fd5754c14350b96b796f9821a540d1238cdc29c40f5c0eb12b8d",
    "class-from-editor.json": "0f1317f31e40a1f1b61179c8cc9f75106385b48efb469be365ffdedf7525cbad",
    "class.json": "505b3e679a3c9d3deb1695732f038d5db1d1bb0769a93c7a2a2f535b1d56a825",
    "feat.json": "2a6dee484b9b183403cd7a9c95fb9b555eba78c71302849c93cefd6b792ec2cc",
    "item.json": "43100e75a2567c24b0115f621f3711a3e55b473eba23e5dd3871fb47d2873faa",
    "optionalfeature.json": "db991b10ae057b0a8e1541aafe4a2b9eb15706b181ab2b7a650eb72538093f7f",
    # the editor's species since dnd 528a87b: dnd's keys (common, primordial), an own language and a hinted pick (no
    # effects)
    "species-from-editor.json": "e07a07470c83b5554d1e14d74158de4d67a4b62ba029ddd94caf7c4b619699b1",
    "species.json": "0746eb02e91b7a3d3fe5fddb7e59aac24d154f3a7b604bd1eeeeba163daeec52",
    "spell.json": "aeda409d9da4f00690f16b4e8c5526a3d42e963b204be045cc8120d8150156e6",
    "subclass-from-editor.json": "4061c4e3b8ced69981995c5a36f3d09d066cb6e620a060ebaa10a723e79aaf1f",
    "subclass.json": "cab7fc93cb27703c5d12d5193784111f1d01ca254eef17a44118f0b450de5150",
    "subspecies-from-editor.json": "d871e6d429ae21f18dae2d4dd1eda5ff85b5c74cd824c9888d6e84d896741a01",
    # open materials of wave 1 (spell, item, feat) and wave 2 (species, subclass); Accelerando's classes (bard) from
    # Open5e v1 since spell-classes (with none it built as 74e49e3b…), its Target line and material from the A5E SRD's
    # spell chapter since the A5E spells wave (before it: 76c36b57…), its Ukrainian text corrected by that wave's
    # translation review (before it: 5125bca6…)
    "spell/a5e-ag-001.uk.json:a5e-ag_accelerando": "bf16cc95c8286b92ace320c2b57740d3f4d0014c6d46e405b4a0bb2639d69261",
    "item/vom-001.uk.json:vom_aberrant-agreement": "f14a106c71df913ad17a09b79a93936ee19f8db2b268394abd116502c34caee9",
    "feat/a5e-ag-001.uk.json:a5e-ag_ace-driver": "d86b2db110fb11f283deb6af0cfb308e58872bb8bd75c1425b8bf169bd142429",
    "species/toh-001.uk.json:toh_alseid": "b21e5e541d4c486b0c348e019a0cce43e09310513e384cb145192af2b1d3ea94",
    "subclass/tdcs-001.uk.json:tdcs_blood-domain": "3e45e31bbd6660811c45a980321e62bb1661ab4453484646a3bcb64ad1dd3378",
}


def _old_draft(name: str) -> tuple[str, Draft]:
    if ":" in name:
        path, source_key = name.split(":")
        records = json.loads((CONTENT / path).read_text(encoding="utf-8"))["records"]
        found = next(record for record in records if record["source_key"] == source_key)
        return found["kind"], Draft.from_json(found["draft"])
    category = name.removesuffix(".json").removesuffix("-from-editor")
    category = "species" if category == "subspecies" else category
    return category, Draft.from_json(json.loads((FIXTURES / name).read_text(encoding="utf-8")))


@pytest.mark.parametrize("name", BEFORE_EFFECTS)
def test_an_entry_without_effects_builds_exactly_as_before(contract, name):
    category, draft = _old_draft(name)
    subrace_of = draft.data.get("subrace_of")
    parent = dnd_parent(subrace_of) if subrace_of and not subrace_of.startswith("homebrew/") else None

    built = build_records(ENTRY_ID, category, draft, contract, parent)

    assert not isinstance(built, list), built
    assert content_hash(*built) == BEFORE_EFFECTS[name]


def test_every_category_has_an_old_entry():
    assert {_old_draft(name)[0] for name in BEFORE_EFFECTS} == {
        "class",
        "subclass",
        "species",
        "background",
        "feat",
        "optionalfeature",
        "spell",
        "item",
    }


# --- the rules the schema can't say (Review Focus 1, 2) ------------------------------------


def test_a_duplicate_id_across_features_is_refused_with_its_path(contract):
    draft = with_feature_effects(fixture("subclass"), block(SENSE), block({**SENSE, "range": 120}))

    assert problems("subclass", draft, contract) == [("features.1.effects.grants.0.id", EFFECT_INVALID)]


def test_a_duplicate_id_within_a_block_is_refused(contract):
    draft = item(block(SENSE, {**SENSE, "range": 30}))

    assert problems("item", draft, contract) == [("data.effects.grants.1.id", EFFECT_INVALID)]


def test_a_publish_breaking_a_rule_is_refused_and_builds_nothing(service, store):
    entry = service.create(ALICE, "item", item(block(SENSE, {**SENSE, "range": 30})))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed) == (0, False)
    assert [(p.path, p.code) for p in result.problems] == [("data.effects.grants.1.id", EFFECT_INVALID)]
    assert store.latest(entry.id) is None


def test_a_charge_cost_without_charges_is_refused(contract):
    draft = item(block({**SPELL, "cost": {"charges": 3}}))

    assert problems("item", draft, contract) == [("data.effects.grants.0.cost", EFFECT_INVALID)]


def test_a_charge_cost_above_the_charges_is_refused(contract):
    draft = item(block({**SPELL, "cost": {"charges": 9}}, charges=CHARGES))

    assert problems("item", draft, contract) == [("data.effects.grants.0.cost", EFFECT_INVALID)]


def test_choose_on_a_sense_is_refused_by_the_schema(contract):
    draft = item(block({**SENSE, "choose": {"count": 1, "from": ["a", "b"]}}))

    assert problems("item", draft, contract) == [("data.effects.grants.0.choose", EFFECT_INVALID)]


def test_choose_more_than_offered_is_refused(contract):
    grant = {"id": "asi", "type": "ability", "mode": "bonus", "value": 1, "choose": {"count": 3, "from": ["str"]}}
    draft = replace(fixture("feat"), data={**fixture("feat").data, "effects": block(grant)})

    assert problems("feat", draft, contract) == [("data.effects.grants.0.choose.count", EFFECT_INVALID)]


def test_attuned_effects_need_an_item_that_attunes(contract):
    on_block = item(block(SENSE, active="attuned"), attunement=False)
    on_grant = item(block({**SENSE, "active": "attuned"}), attunement=False)

    assert problems("item", on_block, contract) == [("data.effects.active", EFFECT_INVALID)]
    assert problems("item", on_grant, contract) == [("data.effects.grants.0.active", EFFECT_INVALID)]
    assert not isinstance(
        build_records(ENTRY_ID, "item", item(block(SENSE, active="attuned"), attunement=True), contract), list
    )


def test_an_effect_may_only_narrow_the_items_condition(contract):
    explicit = item(block({**SENSE, "active": "carried"}, active="equipped"), attunement=False)
    # an item that attunes is «налаштовано» unless its block says otherwise
    default = item(block({**SENSE, "active": "equipped"}), attunement=True)
    narrower = item(block({**SENSE, "active": "equipped"}, active="carried"), attunement=False)

    assert problems("item", explicit, contract) == [("data.effects.grants.0.active", EFFECT_INVALID)]
    assert problems("item", default, contract) == [("data.effects.grants.0.active", EFFECT_INVALID)]
    assert not isinstance(build_records(ENTRY_ID, "item", narrower, contract), list)


def test_an_item_that_attunes_applies_its_effects_only_attuned(contract):
    """Owner's decision 8: strict attunement, no weaker condition on the block or a grant."""
    on_block = item(block(SENSE, active="equipped"), attunement=True)
    on_grant = item(block({**SENSE, "active": "carried"}, active="attuned"), attunement=True)
    weaker_both = item(block({**SENSE, "active": "equipped"}, active="carried"), attunement=True)
    attuned = item(block({**SENSE, "active": "attuned"}, active="attuned"), attunement=True)

    assert problems("item", on_block, contract) == [("data.effects.active", EFFECT_INVALID)]
    assert problems("item", on_grant, contract) == [("data.effects.grants.0.active", EFFECT_INVALID)]
    assert problems("item", weaker_both, contract) == [
        ("data.effects.active", EFFECT_INVALID),
        ("data.effects.grants.0.active", EFFECT_INVALID),
    ]
    assert not isinstance(build_records(ENTRY_ID, "item", attuned, contract), list)


def test_only_an_item_has_active_and_charges(contract):
    feat = fixture("feat")
    draft = replace(feat, data={**feat.data, "effects": block({**SENSE, "active": "equipped"}, active="carried")})

    assert problems("feat", draft, contract) == [
        ("data.effects.active", EFFECT_INVALID),
        ("data.effects.grants.0.active", EFFECT_INVALID),
    ]


def test_charges_nothing_spends_on_a_full_block(contract):
    full = item(block(SENSE, charges=CHARGES))
    partial = item({**block(SENSE, charges=CHARGES), "coverage": "partial"})

    assert problems("item", full, contract) == [("data.effects.charges", EFFECT_INVALID)]
    assert not isinstance(build_records(ENTRY_ID, "item", partial, contract), list)


def test_an_empty_block_is_refused_and_one_with_charges_only_is_not(contract):
    """A block that applies nothing (a condition alone included) is refused, as the editor drops it (`isBlank`); a
    charges-only block is an item's pool, «частково» since nothing spends it yet."""
    only_active = item(block(active="carried"))
    empty_feature = with_feature_effects(fixture("subclass"), block())
    charges_only = item({**block(charges=CHARGES), "coverage": "partial"})

    assert problems("item", only_active, contract) == [("data.effects", EFFECT_INVALID)]
    assert problems("subclass", empty_feature, contract) == [("features.0.effects", EFFECT_INVALID)]
    assert not isinstance(build_records(ENTRY_ID, "item", charges_only, contract), list)


def test_a_feature_effect_starts_no_lower_than_its_feature(contract):
    draft = with_feature_effects(fixture("subclass"), block({**SENSE, "level": 2}))  # the feature is level 3
    capped = with_feature_effects(fixture("subclass"), block({**SENSE, "level_max": 2}))

    assert problems("subclass", draft, contract) == [("features.0.effects.grants.0.level", EFFECT_INVALID)]
    assert problems("subclass", capped, contract) == [("features.0.effects.grants.0.level_max", EFFECT_INVALID)]


def test_a_magic_bonus_needs_a_base_it_can_be_on(contract):
    no_base = item(magic_bonus=1)
    other = item(magic_bonus=2, item_base={"kind": "other"})
    weapon = item(magic_bonus=2, item_base={"key": "longsword", "kind": "weapon"})
    # dnd 8f15413: +1 arrows (the bonus goes to the attack and damage of the weapon that shoots them)
    arrows = item(magic_bonus=1, item_base={"kind": "ammunition", "key": "arrow"})

    assert problems("item", no_base, contract) == [("data.magic_bonus", EFFECT_INVALID)]
    assert problems("item", other, contract) == [("data.magic_bonus", EFFECT_INVALID)]
    assert not isinstance(build_records(ENTRY_ID, "item", arrows, contract), list)
    compendium, _ = build_records(ENTRY_ID, "item", weapon, contract)
    assert list(compendium["data"])[-2:] == ["item_base", "magic_bonus"]
    assert list(compendium["data"]["item_base"]) == ["kind", "key"]


def test_effects_where_the_contract_has_none(contract):
    spell = fixture("spell")
    on_spell = replace(spell, data={**spell.data, "effects": block(SENSE)})
    subclass = fixture("subclass")
    on_subclass = replace(subclass, data={**subclass.data, "effects": block(SENSE)})
    base_on_feat = replace(fixture("feat"), data={**fixture("feat").data, "item_base": {"kind": "other"}})

    assert problems("spell", on_spell, contract) == [("data.effects", EFFECT_INVALID)]
    assert problems("subclass", on_subclass, contract) == [("data.effects", EFFECT_INVALID)]
    assert problems("feat", base_on_feat, contract) == [("data.item_base", EFFECT_INVALID)]


def test_a_species_may_carry_effects_of_its_own(contract):
    """dnd 42ce73b: an open-material species writes its traits as text with no feature list, so its effects are the
    record's (`data.effects`, character level)."""
    species = fixture("species")
    draft = replace(species, data={**species.data, "effects": block(SENSE)})

    built = build_records(ENTRY_ID, "species", draft, contract)

    assert not isinstance(built, list), built
    assert built[0]["data"]["effects"] == block(SENSE)


def test_a_species_effect_id_is_unique_with_its_features(contract):
    species = with_feature_effects(fixture("species"), block(SENSE))
    draft = replace(species, data={**species.data, "effects": block({**SENSE, "range": 120})})

    assert problems("species", draft, contract) == [("features.0.effects.grants.0.id", EFFECT_INVALID)]


def test_a_dnd_spell_must_be_dnds(contract):
    named = item(block({**SPELL, "spell": {"name_en": "Fireballl"}}))
    chosen = item(block({"id": "pick", "type": "spell", "choose": {"count": 1, "from": [{"name_en": "Nope"}]}}))
    listed = with_feature_effects(
        fixture("subclass"),
        block({"id": "list", "type": "spell_list", "class": "ranger", "by_level": {"3": [{"name_en": "Nope"}]}}),
    )

    assert problems("item", named, contract) == [("data.effects.grants.0.spell", EFFECT_INVALID)]
    assert problems("item", chosen, contract) == [("data.effects.grants.0.choose.from.0", EFFECT_INVALID)]
    assert problems("subclass", listed, contract) == [("features.0.effects.grants.0.by_level.3.0", EFFECT_INVALID)]


def test_a_schema_problem_in_a_feature_is_at_the_drafts_path(contract):
    """The record lists features by level; the problem names the draft's feature."""
    draft = fixture("subclass")
    late, early = replace(draft.features[1], level=9), replace(draft.features[0], level=3)
    draft = replace(draft, features=(late, early))
    draft = with_feature_effects(draft, block({**SENSE, "range": 61}))

    assert problems("subclass", draft, contract) == [("features.0.effects.grants.0.range", EFFECT_INVALID)]


def test_schema_problems_come_in_the_grants_order(contract):
    grants = [{**SENSE, "id": f"s{index}", "range": 30 + 5 * index} for index in range(11)]
    grants[2]["range"], grants[10]["range"] = 7, 9

    found = build_records(ENTRY_ID, "item", item(block(*grants)), contract)

    assert [problem.path for problem in found] == ["data.effects.grants.2.range", "data.effects.grants.10.range"]


def test_schema_problems_say_what_is_wrong(contract):
    draft = item(block({"id": "Bad Id", "type": "speed", "movement": "fly", "mode": "bonus"}))

    found = build_records(ENTRY_ID, "item", draft, contract)

    assert {(problem.path, problem.message_uk) for problem in found} == {
        ("data.effects.grants.0.id", "Неправильний формат"),
        ("data.effects.grants.0.value", "Немає обовʼязкового поля"),
    }


def test_a_block_with_both_key_and_choice_says_choose_one(contract):
    grant = {"id": "asi", "type": "ability", "ability": "str", "mode": "bonus", "value": 1}
    both = {**grant, "choose": {"count": 1, "from": ["str", "dex"]}}
    feat = fixture("feat")

    found = build_records(ENTRY_ID, "feat", replace(feat, data={**feat.data, "effects": block(both)}), contract)

    assert [(problem.path, problem.code) for problem in found] == [("data.effects.grants.0", EFFECT_INVALID)]


# --- dnd e78fb62: a bonus may let the player choose its target ---------------------------------------------------

PASSIVES = ["passive:perception", "passive:investigation", "passive:insight"]
#: A5E Haunted's Silent Aid: +2 to the passive Perception, Investigation or Insight, the player's choice.
SILENT_AID = {"id": "aid", "type": "bonus", "value": 2, "choose": {"count": 1, "from": PASSIVES}}


def background_with(*grants: dict) -> Draft:
    background = fixture("background")
    return replace(background, data={**background.data, "effects": block(*grants)})


def test_a_bonus_may_let_the_player_choose_its_target(contract):
    shuffled = {"choose": {"from": PASSIVES, "count": 1}, "value": 2, "type": "bonus", "id": "aid"}

    built = build_records(ENTRY_ID, "background", background_with(shuffled), contract)

    assert isinstance(built, tuple), built
    [grant] = built[0]["data"]["effects"]["grants"]
    assert grant == SILENT_AID
    assert list(grant) == ["id", "type", "value", "choose"]
    assert list(grant["choose"]) == ["count", "from"]


@pytest.mark.parametrize(
    ("grant", "path"),
    [
        ({**SILENT_AID, "target": "initiative"}, "data.effects.grants.0"),  # a target or a choice, not both
        ({key: value for key, value in SILENT_AID.items() if key != "choose"}, "data.effects.grants.0.target"),
        ({**SILENT_AID, "choose": {"count": 1, "from": "any"}}, "data.effects.grants.0.choose.from"),  # no «any»
        (
            {**SILENT_AID, "choose": {"count": 1, "from": ["passive:perception", "luck"]}},
            "data.effects.grants.0.choose.from.1",
        ),
        ({**SILENT_AID, "choose": {"count": 4, "from": PASSIVES}}, "data.effects.grants.0.choose.count"),
    ],
)
def test_a_bonus_choice_is_of_the_bonus_targets(contract, grant, path):
    assert problems("background", background_with(grant), contract) == [(path, EFFECT_INVALID)]


# --- spells the effects name: only public, published, live homebrew spells (Review Focus 3) --


@pytest.fixture
def store() -> InMemoryEntryStore:
    return InMemoryEntryStore()


@pytest.fixture
def service(store, contract) -> AuthoringService:
    return AuthoringService(store, contract, FixedClock(at(2026, 12, 2)), RecordingBus())


def a_spell(service, visibility: Visibility = Visibility.PUBLIC, *, publish: bool = True) -> str:
    entry = service.create(BOB, "spell", fixture("spell"))
    if publish:
        service.publish(BOB, entry.id)
    service.set_sharing(BOB, entry.id, visibility, True)
    return entry.id


def wand(spell_id: str) -> Draft:
    grant = {**SPELL, "spell": {"homebrew": spell_id}, "cost": {"charges": 2}}
    return item(block(grant, charges=CHARGES, active="attuned"), attunement=True)


def test_a_public_homebrew_spell_is_accepted(service, store):
    spell_id = a_spell(service)
    entry = service.create(ALICE, "item", wand(spell_id))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.problems) == (1, [])
    grants = store.version(entry.id, 1).compendium["data"]["effects"]["grants"]
    assert grants[0]["spell"] == {"homebrew": spell_id}


def _archived(service, spell_id: str) -> str:
    service.archive(BOB, spell_id)
    return spell_id


@pytest.mark.parametrize(
    "make",
    [
        pytest.param(lambda service: a_spell(service, Visibility.PRIVATE), id="private"),
        pytest.param(lambda service: a_spell(service, Visibility.LINK), id="by-link"),
        pytest.param(lambda service: a_spell(service, publish=False), id="unpublished"),
        pytest.param(lambda service: _archived(service, a_spell(service)), id="archived"),
        pytest.param(lambda service: "hb-aaaaaaaaaa", id="unknown"),
    ],
)
def test_an_unavailable_homebrew_spell_is_refused(service, store, make):
    spell_id = make(service)
    entry = service.create(ALICE, "item", wand(spell_id))

    result = service.publish(ALICE, entry.id)

    assert (result.n, result.changed) == (0, False)
    assert [(p.path, p.code) for p in result.problems] == [("data.effects.grants.0.spell", EFFECT_SPELL_UNAVAILABLE)]
    assert spell_id in result.problems[0].message_uk
    assert store.latest(entry.id) is None


def test_a_spell_to_choose_from_and_in_a_feature_are_checked_too(service):
    private = a_spell(service, Visibility.PRIVATE)
    choice = {
        "id": "pick",
        "type": "spell",
        "choose": {"count": 1, "from": [{"name_en": "Bless"}, {"homebrew": private}]},
    }
    draft = with_feature_effects(fixture("subclass"), None, block(choice))
    entry = service.create(ALICE, "subclass", draft)

    result = service.publish(ALICE, entry.id)

    assert [(p.path, p.code) for p in result.problems] == [
        ("features.1.effects.grants.0.choose.from.1", EFFECT_SPELL_UNAVAILABLE)
    ]


def test_an_import_naming_an_unavailable_spell_in_effects_is_rejected(service, store):
    source = EntrySource(
        source_key="magicitems/fbt/wand",
        document_key="fbt",
        document_title="Frontier Border Tales",
        publisher="Example Press",
        authors="A. Author",
        game_system="5e-2014",
        license="CC-BY-4.0",
        url="https://example.org/fbt/wand",
    )

    with pytest.raises(ImportRejected) as rejected:
        service.import_entry(source, "item", wand("hb-aaaaaaaaaa"))

    assert [(p.path, p.code) for p in rejected.value.problems] == [
        ("data.effects.grants.0.spell", EFFECT_SPELL_UNAVAILABLE)
    ]
    assert store.entries == {}


def test_homebrew_spell_refs_lists_every_place():
    by_level = {"5": [{"homebrew": "hb-cccccccccc"}], "3": [{"name_en": "Bless"}, {"homebrew": "hb-bbbbbbbbbb"}]}
    listed = {"id": "list", "type": "spell_list", "class": "ranger", "by_level": by_level}
    draft = with_feature_effects(fixture("subclass"), block(listed))

    assert homebrew_spell_refs("subclass", draft.data, draft.features) == [
        ("features.0.effects.grants.0.by_level.3.1", "hb-bbbbbbbbbb"),
        ("features.0.effects.grants.0.by_level.5.0", "hb-cccccccccc"),
    ]


# --- the record's grants, for the catalog --------------------------------------------------


def test_record_effects_lists_the_records_and_the_features_grants():
    by_name = {record["compendium"]["name_en"]: record["compendium"] for record in library()}

    wand_grants = record_effects(by_name["Wand of Copper Sparks"])
    watch = record_effects(by_name["Silent Watch"])

    assert [(item["grant"]["id"], item["feature"]) for item in wand_grants] == [
        ("lightning-bolt", None),
        ("thunderwave", None),
        ("spark", None),
    ]
    assert [(item["grant"]["type"], item["feature"]) for item in watch] == [
        ("proficiency", {"name": "Нічний дозор", "level": 3}),
        ("sense", {"name": "Нічний дозор", "level": 3}),
    ]
    assert record_effects({"data": {"item_type": "wand"}}) == []
    assert wand_grants[0]["block"] == {"active": "attuned", "coverage": "full", "charges": True, "attunement": True}
    assert watch[0]["block"] == {"active": None, "coverage": "full", "charges": False}


def test_record_effects_copies():
    compendium = library()[0]["compendium"]
    found = record_effects(compendium)
    found[0]["grant"]["id"] = "changed"

    assert compendium["data"]["effects"]["grants"][0]["id"] == "lightning-bolt"


def test_effects_slice_gives_the_same_grants_without_the_texts():
    for record in library():
        compendium = record["compendium"]

        sliced = effects_slice(compendium)

        assert [(item["grant"], item["block"]) for item in record_effects(sliced)] == [
            (item["grant"], item["block"]) for item in record_effects(compendium)
        ]
        assert "text_uk" not in json.dumps(sliced)
        features = sliced["data"].get("homebrew", {}).get("features", [])
        assert all(set(feature) <= {"has_text", "effects"} for feature in features)  # no feature name or text
    watch = next(r["compendium"] for r in library() if r["compendium"]["name_en"] == "Silent Watch")
    assert [set(feature) for feature in effects_slice(watch)["data"]["homebrew"]["features"]] == [
        {"has_text", "effects"},
        {"has_text"},  # a feature with text and no block: kept, it leaves the entry «частково»
    ]
    assert effects_slice({"data": {"homebrew": {"features": [{"text": " "}, 3]}}}) == {
        "data": {"homebrew": {"features": [{"has_text": False}, {"has_text": False}]}}
    }
    assert effects_slice({"data": {"item_type": "wand", "attunement": None}}) == {"data": {}}
    assert effects_slice({}) == {"data": {}}


def test_effects_slice_carries_the_mechanics_keys_the_catalog_reads():
    """A background's fixed skills and a species' darkvision (catalog facets D5, D7), from the version's mechanics
    record; nothing else of it, and no `mechanics` key when it has none of them."""
    mechanics = {"skill_proficiencies": ["stealth"], "darkvision": 60, "languages": ["common"], "speed": 30}

    assert effects_slice({"data": {}}, mechanics) == {
        "data": {},
        "mechanics": {"skill_proficiencies": ["stealth"], "darkvision": 60},
    }
    assert effects_slice({"data": {}}, {"darkvision": 0, "skill_proficiencies": None}) == {
        "data": {},
        "mechanics": {"darkvision": 0},
    }
    assert effects_slice({"data": {}}, {"languages": []}) == {"data": {}}
    assert effects_slice({"data": {}}, None) == {"data": {}}
    sliced = effects_slice({"data": {}}, mechanics)
    sliced["mechanics"]["skill_proficiencies"].append("arcana")
    assert mechanics["skill_proficiencies"] == ["stealth"]  # a copy


def test_effects_slice_calls_blank_what_python_strips():
    """A feature's text is blank when `strip()` leaves nothing: newlines, tabs, NBSP and the Unicode spaces too.
    PostgreSQL's `EFFECTS_SLICE` must agree on the same texts (tests/integration/test_postgres_entries.py)."""
    texts = [*BLANK_TEXTS, *NOT_BLANK_TEXTS]
    compendium = {"data": {"homebrew": {"features": [{"text": text} for text in texts]}}}

    found = [feature["has_text"] for feature in effects_slice(compendium)["data"]["homebrew"]["features"]]

    assert found == [False] * len(BLANK_TEXTS) + [True] * len(NOT_BLANK_TEXTS)


def test_postgres_blank_is_every_character_python_strips():
    """`EFFECTS_SLICE` calls a text blank when `NOT_BLANK` finds nothing in it; its class lists every character
    `str.isspace()` counts (PostgreSQL's `btrim` trims only spaces, its `[:space:]` follows the locale). The pattern's
    `\\uXXXX` escapes read the same in PostgreSQL's regex as in Python's `re`."""
    assert set(BLANK) == {chr(code) for code in range(0x110000) if chr(code).isspace()}
    assert f"~ '{NOT_BLANK}'" in EFFECTS_SLICE
    for text in [*BLANK_TEXTS, *NOT_BLANK_TEXTS]:
        assert bool(re.search(NOT_BLANK, text)) == bool(text.strip()), repr(text)


ACTION = {"id": "act", "type": "action", "name": "Подих", "activation": "action", "text": "Дією ви видихаєте."}


@pytest.mark.parametrize("category", ["subclass", "species"])
def test_an_effect_repeating_its_features_uses_is_refused(contract, category):
    """The feature's `uses` is its counter on the sheet: an effect with the same uses would be a second one."""
    draft = fixture(category)
    uses = draft.features[0].uses
    repeated = with_feature_effects(draft, block({**ACTION, "uses": uses.count, "per": uses.per}))

    assert problems(category, repeated, contract) == [("features.0.effects.grants.0.uses", EFFECT_INVALID)]


def test_an_effect_with_its_own_counter_or_none_is_kept(contract):
    draft = fixture("species")
    other = "long" if draft.features[0].uses.per == "short" else "short"

    for grant in (ACTION, {**ACTION, "uses": draft.features[0].uses.count, "per": other}):
        built = build_records(ENTRY_ID, "species", with_feature_effects(draft, block(grant)), contract)
        assert not isinstance(built, list), built
