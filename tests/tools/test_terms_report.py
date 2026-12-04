"""`tools.open5e.terms_report` on a tiny fixture (`fixtures/terms_report/`): two batches, a term with a variant in
several forms and two batches, a variant the term's `context` allows in one phrase, a record whose English lacks the
term, a spell, and two dnd spells to refresh."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tools.open5e import terms_report
from tools.open5e.common import REPO
from tools.open5e.terms_report import (
    Batch,
    Record,
    Term,
    TermCount,
    _Matcher,
    count_terms,
    english_pattern,
    load_terms,
    main,
    read_batches,
    referenced_counts,
    refresh_referenced,
    render,
    term_pattern,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "terms_report"
TERMS = FIXTURE / "terms.yml"
NOTES = FIXTURE / "notes.md"
CONTENT = FIXTURE / "content"
#: The real term table.
TABLE = REPO / "translation" / "terms-homebrew.yml"


@pytest.fixture(scope="module")
def counts():
    return {found.term.key: found for found in count_terms(load_terms(TERMS), read_batches(CONTENT))}


@pytest.fixture(scope="module")
def report():
    return render(count_terms(load_terms(TERMS), read_batches(CONTENT)), NOTES.read_text(encoding="utf-8"))


# --- matching -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lemma", "written"),
    [
        ("велетенський", "велетенського"),
        ("велетенський", "Велетенські"),
        ("потвора", "потворою"),
        ("біс", "бісів"),
        ("невразливість", "невразливості"),
        ("закляття", "заклять"),
        ("слово-команда", "слово-команду"),
        ("КС закляття", "КС заклять"),
        ("втрачає свідомість", "втрачаєте свідомість"),
        ("прив’язаність", "прив’язаності"),
        ("Великий Древній", "великих древніх"),
        # A masculine noun's і in its closed last syllable alternates with о or е.
        ("простір", "простору"),
        ("незайнятий простір", "незайняті простори"),
        ("вільний простір", "вільному просторі"),
        ("попіл", "попелу"),
        ("камінь", "каменя"),
        # A fleeting о or е drops out.
        ("мішечок", "мішечка"),
        ("мішечок", "мішечком"),
        ("гаманець", "гаманця"),
    ],
)
def test_a_lemma_matches_its_word_forms(lemma, written):
    assert term_pattern(lemma).fullmatch(written)


@pytest.mark.parametrize(
    ("lemma", "written"),
    [
        ("чорт", "чортеня"),
        ("чорт", "чорний"),
        ("біс", "бісер"),
        ("жир", "жирний"),
        ("план", "площина"),
        ("падає ниць", "ниць"),
        ("Уважність", "уважно"),
        ("невразливість", "невразлива"),
        ("закляттів", "закляття"),
        ("простір", "прострілу"),
        # A short stem keeps its vowel: «біс» is never «босий».
        ("біс", "босий"),
        ("мішечок", "мішка"),
        ("інструмент", "інструмнта"),
    ],
)
def test_a_lemma_does_not_match_other_words(lemma, written):
    assert not term_pattern(lemma).search(written)


def test_english_alternatives_and_plurals():
    assert english_pattern("immunity; immune").search("It is immune to fire")
    assert english_pattern("giant (in beast names: giant spider, giant eagle…)").search("two Giants")
    assert english_pattern("Plane of Shadow (Shadow Realm; Midgard's Shadowfell)").search("the Shadow Realm")
    assert english_pattern("Hit Die / Hit Dice").search("spend Hit Dice")
    assert not english_pattern("imp").search("impossible")
    assert not english_pattern("plane (of existence)").search("a planet")
    # A capitalised term only capitalised (the size, not any small thing), unless written in any case.
    assert english_pattern("Small").search("a Small creature")
    assert not english_pattern("Small").search("a small box")
    assert english_pattern("monstrosity").search("Monstrosities and beasts")
    assert english_pattern("Quarterstaff", any_case=True).search("a quarterstaff")


def matcher(en: str, section: str = "terms") -> _Matcher:
    return _Matcher(Term("test", en, en, "лема", (), "", section))


@pytest.mark.parametrize(
    ("en", "section", "english"),
    [
        ("monstrosity", "terms", "It works on beasts and monstrosities."),
        ("<Name> Domain Spells; Circle Spells; Oath Spells", "terms", "**Wind Domain Spells (table)**"),
        ("Identify", "dnd_spells", "The rod identifies the item."),
    ],
)
def test_a_record_the_english_pattern_matches_counts(en, section, english):
    """The quick text check before the pattern never drops a record the pattern itself matches."""
    found = matcher(en, section)
    assert found.english.search(english)
    assert found.counts_for(Record("key", (english,), ("текст",)))


def test_a_record_without_the_term_does_not_count():
    assert not matcher("monstrosity").counts_for(Record("key", ("A monster.",), ("текст",)))


# --- counts ---------------------------------------------------------------------


def test_a_record_counts_only_when_its_english_has_the_term(counts):
    monstrosity = counts["creature_types.monstrosity"]
    # vom_ugly-mask has «потвори» and «потвору» in Ukrainian, but no «monstrosity» in English.
    assert monstrosity.records == 2
    assert monstrosity.canon == 2
    assert monstrosity.replace == 3


def test_variant_forms_and_batches_are_counted(counts):
    (variant,) = counts["creature_types.monstrosity"].variants
    assert variant.lemma == "потвора"
    assert variant.total == 3
    assert dict(variant.forms) == {"потвора": 1, "потвори": 1, "потворою": 1}
    assert dict(variant.batches) == {"spell/deepm-001": 2, "item/vom-001": 1}


def test_a_phrase_the_context_allows_is_left(counts):
    insight = counts["skills.insight"]
    # «Прозріння свічки» (the spell's name) is allowed by the context; «(Прозріння)» for the skill is not.
    assert (insight.records, insight.canon, insight.replace, insight.left) == (1, 0, 1, 1)


def test_a_spell_counts_where_the_english_names_it(counts):
    slither = counts["spells: deepm_slither"]
    assert (slither.records, slither.canon, slither.replace) == (2, 1, 1)


def test_the_table_catches_the_wrong_genitive_plural_where_the_english_says_spells():
    """«закляттів» (right: «заклять») where the English says «spells», as in «cast one of the following spells»."""
    terms = [term for term in load_terms(TABLE, section="terms") if "закляттів" in term.variants]
    record = Record("vom_x", ("You can cast one of the following spells.",), ("Ви чаруєте одне з таких закляттів.",))
    found = count_terms(terms, [Batch("item/vom-001", (record,))])
    assert [(one.records, one.replace) for one in found if one.replace] == [(1, 1)]


# --- the report -----------------------------------------------------------------


def test_report_top_table(report):
    assert "| 1 | monstrosity | «чудовисько» | «потвора» 3 |" in report
    assert "| 2 | Insight | «Проникливість» | «Прозріння» 1 |" in report
    assert "| 3 | Slither (закляття) | «Сповзання» | «ковзання» 1 |" in report


def test_report_term_section(report):
    section = (
        "### monstrosity → «чудовисько» (`creature_types.monstrosity`)\n"
        "\n"
        "Записів із терміном: 2; канон уже стоїть: 2×; замінити: 3×.\n"
        "\n"
        "- «потвора» — 3× («потвора» 1, «потвори» 1, «потворою» 1)\n"
        "  - `item/vom-001` 1, `spell/deepm-001` 2\n"
    )
    assert section in report


def test_report_context_line(report):
    assert "Записів із терміном: 1; канон уже стоїть: 0×; замінити: 1×; лишено за context: 1×." in report
    assert "### Slither (закляття) → «Сповзання» (`spells: deepm_slither`)" in report


def test_report_terms_without_differences_and_notes(report):
    assert "## Без розбіжностей" in report
    assert "ooze — «слиз»" in report
    assert report.endswith("## Нотатки вручну\n\nЦей розділ переноситься у звіт дослівно.\n")


def test_report_bytes_do_not_depend_on_the_hash_seed(tmp_path):
    """Two processes with different string hashing (set and dict order of strings) write the same bytes."""
    written = []
    for seed in ("0", "1"):
        out = tmp_path / f"report-{seed}.md"
        args = ["--terms", str(TERMS), "--notes", str(NOTES), "--content", str(CONTENT), "--out", str(out)]
        env = {**os.environ, "PYTHONHASHSEED": seed}
        subprocess.run([sys.executable, "-m", "tools.open5e.terms_report", *args], cwd=REPO, env=env, check=True)
        written.append(out.read_bytes())
    assert written[0] == written[1]


# --- referenced -------------------------------------------------------------------


def test_referenced_counts_spell_mentions():
    found = referenced_counts(load_terms(TERMS, section="dnd_spells"), read_batches(CONTENT))
    # Arcane Lock: both mentions; Wish: «cast wish» and «wish* (3 charges)», not «as often as you wish».
    assert found == {"Arcane Lock": 2, "Wish": 2}


def test_the_tables_dnd_spells_are_dnd_sheets_names_in_order():
    """`dnd_spells` keeps dnd-sheet's pinned Ukrainian names (`translation/names/spells.json`), sorted by the English,
    and lists the spells the batches name (`--referenced` prints those it lacks; a few of them here)."""
    by_en = {row["en"]: row["name_uk"] for row in json.loads((REPO / "translation/names/spells.json").read_bytes())}
    entries = yaml.safe_load(TABLE.read_text(encoding="utf-8"))["dnd_spells"]
    names = [entry["en"] for entry in entries]
    assert names == sorted(names)
    assert [entry["en"] for entry in entries if by_en.get(entry["en"]) != entry["uk"]] == []
    assert {"Shillelagh", "Mass Heal", "Contact Other Plane", "Continual Flame"} <= set(names)


def mentions(name: str, english: str) -> int:
    record = Record("vom_x", (english,), ("текст",))
    return referenced_counts([name], [Batch("item/vom-001", (record,))])[name]


@pytest.mark.parametrize(
    "english",
    [
        "You can cast Magic Weapon on it.",  # title case, as dnd writes the name
        "It works like *magic weapon*, but longer.",  # starred: Open5e's mark for a spell's name
        "It works like _magic weapon_, but longer.",
        "Only one target, as with [magic weapon](https://api.open5e.com/spells/magic-weapon).",
        "It works like the magic weapon spell.",  # what one-word names count too: before «spell», after «cast»
        "You can cast magic weapon (2 charges).",
        "A creature that casts magic weapon on it.",
    ],
)
def test_a_multi_word_spell_counts_written_as_a_name(english):
    assert mentions("Magic Weapon", english) == 1


@pytest.mark.parametrize(
    ("name", "english"),
    [
        ("Conjure Fey", "Conjure Fey Hound You summon a fey hound."),
        ("Faerie Fire", "Mass Faerie Fire You can place up to three motes."),
        ("Life Transference", "Life Transference Arrow You create a glowing arrow."),
        ("Dragon’s Breath", "Red Dragon’s Breath (Very Rare). This firework explodes."),
    ],
)
def test_title_case_inside_a_longer_capitalised_name_is_no_mention(name, english):
    assert mentions(name, english) == 0


def test_title_case_as_a_heading_is_a_mention():
    assert mentions("Fog Cloud", "The gas dissipates. Fog Cloud. While holding the wand, you can cast it.") == 1


def test_a_spell_counts_by_its_srd_name_too():
    assert mentions("Evard’s Black Tentacles", "Evard’s Black Tentacles and Black Tentacles") == 2


@pytest.mark.parametrize(
    "english",
    [
        "You gain a +1 bonus to attack and damage rolls made with this magic weapon.",
        "While holding the magic weapon, you can speak its command word.",
        "Magic weapon or not, it breaks.",  # one capital is a sentence's, not the name's
        "a magic Weapon",
    ],
)
def test_a_multi_word_spell_name_as_a_plain_phrase_is_no_mention(english):
    assert mentions("Magic Weapon", english) == 0


#: Real sentences of the batches where a spell context covers a list or a coordination of names.
SHABTI = (
    "You can use a bonus action to command it to cast cure wounds (4th-level version), lesser restoration, or "
    "protection from poison on one creature you can see within 30 feet of you."
)
ROD = (
    "You can use an action to cast one of the following spells from the rod: daylight, lesser restoration, or "
    "shield of faith."
)
LIBRAM = (
    "The following spells are written in the book: beacon of hope, bless, calm emotions, commune, cure wounds, "
    "daylight, detect evil and good, divine favor, flame strike, gentle repose, guidance, guiding bolt, heroism, "
    "lesser restoration, light, produce flame, protection from evil and good, sacred flame."
)
EIBON = (
    "The book holds the following spells: semblance of dread*, ectoplasm*, animate dead, speak with dead, emanation "
    "of Yoth*, green decay*, yellow sign*, eldritch communion*, create undead, gate, harm, astral projection, and "
    "Void rift*. Spells marked with an asterisk (*) can be found in Deep Magic for 5th Edition."
)
SITAR = (
    "You can use an action to play the sitar and cast one of the following spells from it, using your spell save DC "
    "and spellcasting ability: create food and water, fly, insect plague, invisibility, levitate."
)
DOUBLOON = "You can be restored to life only by means of a true resurrection or wish spell."
BINDING = "A remove curse or greater restoration spell cast on the creature restores the creature's memory."
INJUNCTION = "Remove curse functions only if the spell slot used to cast it is equal to or higher than this one."
UNCORRUPTED = (
    "You have advantage on saving throws against effects that inflict insanity, such as spells like contact other "
    "plane and symbol, and effects that cause short-term madness."
)
CHARLATAN = (
    "A sword that appears more magical than it really is (its blade is enchanted with continual flame and it is a "
    "mundane weapon)."
)
SHADOW = (
    "These can be replaced with spells related to darkness, illusion, or shadows, such as invisibility or major image."
)


@pytest.mark.parametrize(
    ("name", "english"),
    [
        ("Cure Wounds", SHABTI),
        ("Lesser Restoration", SHABTI),  # «cast A, B, or C»
        ("Protection from Poison", SHABTI),
        ("Lesser Restoration", ROD),  # «the following spells …: A, B, or C»
        ("Shield of Faith", ROD),
        ("Daylight", ROD),
        ("Beacon of Hope", LIBRAM),
        ("Divine Favor", LIBRAM),
        ("Produce Flame", LIBRAM),
        ("Light", LIBRAM),
        ("Create Undead", EIBON),
        ("Astral Projection", EIBON),
        ("Create Food and Water", SITAR),
        ("Fly", SITAR),
        ("True Resurrection", DOUBLOON),  # «A or B spell»
        ("Wish", DOUBLOON),
        ("Remove Curse", BINDING),
        ("Greater Restoration", BINDING),
        ("Remove Curse", INJUNCTION),  # sentence case at a sentence's start, before a verb
        ("Contact Other Plane", UNCORRUPTED),  # «spells like A and B»
        ("Symbol", UNCORRUPTED),
        ("Continual Flame", CHARLATAN),  # «enchanted with A»
        ("Major Image", SHADOW),  # «such as A or B»
        ("Dispel Magic", "Most effects can be removed by dispel magic, greater restoration, or more powerful magic."),
        ("Greater Restoration", "The corruption can be removed with greater restoration or similar magic."),
        ("Remove Curse", "The effect is permanent until remove curse or similar magic is cast on the target."),
        ("Dispel Magic", "A successful dispel magic (DC 13) cast on you awakens you."),  # «(DC …», «successful …»
        ("Remove Curse", "You can end the spell early. Remove curse cast at the spell's level also ends the spell."),
    ],
)
def test_a_spell_context_covers_a_list_of_names(name, english):
    assert mentions(name, english) == 1


@pytest.mark.parametrize(
    ("name", "english"),
    [
        ("Magic Weapon", "You cast the spell on a sword, and the magic weapon glows."),
        ("Magic Weapon", "Such as this magic weapon, the others glow."),
        ("Plant Growth", "A successful Wisdom saving throw negates the damage but doesn’t prevent the plant growth."),
        ("Plant Growth", "It needs natural plant growth, such as the deck of a ship or inside a building."),
        ("Command", "You cast it, and command the creature to flee."),
        ("Resurrection", DOUBLOON),  # the end of «true resurrection», not a name of the coordination
        ("Divination", "It must be a divination or transmutation spell of your choice."),  # schools
        ("Darkness", "Other effects that would obscure your vision, such as rain or darkness, affect you normally."),
        ("Resistance", "The spell is cast but its damage is halved after saving throws, resistance, and the rest."),
    ],
)
def test_a_name_outside_a_list_item_is_no_mention(name, english):
    """A spell context covers whole items of its list, up to the clause's end; a name inside another item is none."""
    assert mentions(name, english) == 0


def test_a_list_ends_with_its_clause():
    # «light» the list's item, not «The light fades» after it.
    assert mentions("Light", "Spells of this list: fire bolt, light. The light fades.") == 1


def test_refresh_referenced_edits_only_the_counts():
    text = TERMS.read_text(encoding="utf-8")
    refreshed = refresh_referenced(text, {"Arcane Lock": 2, "Wish": 1})
    assert refreshed == text.replace("  referenced: 16\n", "  referenced: 2\n")


def test_refresh_referenced_refuses_an_entry_without_the_line():
    text = TERMS.read_text(encoding="utf-8").replace("  referenced: 1\n", "")
    with pytest.raises(ValueError, match="Wish"):
        refresh_referenced(text, {"Arcane Lock": 2, "Wish": 2})


def test_refresh_leaves_the_file_alone_when_nothing_changes(tmp_path, capsys):
    terms = tmp_path / "terms.yml"
    shutil.copy(TERMS, terms)
    argv = ["--terms", str(terms), "--content", str(CONTENT), "--referenced"]
    assert main(argv) == 0
    capsys.readouterr()
    terms.chmod(stat.S_IREAD)  # a write now fails
    try:
        assert main(argv) == 0
    finally:
        terms.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert "referenced: без змін" in capsys.readouterr().out


def test_command_writes_the_report_and_refreshes(tmp_path, capsys):
    terms = tmp_path / "terms.yml"
    shutil.copy(TERMS, terms)
    out = tmp_path / "terms-report.md"
    argv = ["--terms", str(terms), "--notes", str(NOTES), "--content", str(CONTENT), "--out", str(out)]
    assert main(argv) == 0
    assert out.read_text(encoding="utf-8") == render(
        count_terms(load_terms(TERMS), read_batches(CONTENT)), NOTES.read_text(encoding="utf-8")
    )
    assert main([*argv, "--referenced"]) == 0
    assert "  referenced: 2\n" in terms.read_text(encoding="utf-8")
    assert "Arcane Lock: 16 → 2" in capsys.readouterr().out


# --- the committed report -------------------------------------------------------------------------------------------


def test_the_committed_report_is_current():
    """content/open5e/terms-report.md is what the generator writes from the committed table, notes and batches (about
    10 s: every batch, every term)."""
    rendered = render(
        count_terms(load_terms(terms_report.TERMS), read_batches(terms_report.OUT_DIR)),
        terms_report.NOTES.read_text(encoding="utf-8"),
    )
    assert rendered.encode("utf-8") == terms_report.REPORT.read_bytes(), (
        "content/open5e/terms-report.md is stale: run `uv run python -m tools.open5e.terms_report`"
    )


def test_a_report_with_no_differences_says_so_instead_of_an_empty_table():
    text = terms_report.render([], "")
    assert "Розбіжностей немає: кожен термін стоїть у каноні." in text
    assert "| # | Термін |" not in text


def test_a_report_with_no_differences_has_no_empty_term_section_and_shows_what_was_kept():
    small = Term("sizes.small", "Small", "Small", "малий", ("невеликий",), "«невеликими гронами»", "terms", "sizes")
    plane = Term("rules.plane", "plane", "plane", "план", ("площина",), "", "terms", "rules")
    text = terms_report.render([TermCount(small, records=3, canon=4, left=2), TermCount(plane, records=1)], "")
    assert "## За термінами" not in text
    assert "Варіант лишено за context (слово в іншому значенні): Small — 2×." in text
