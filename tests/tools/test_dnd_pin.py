import json
import subprocess
from pathlib import Path

import pytest

from homebrew.authoring.infrastructure.json_contract import repo_contract_dir
from tools import dnd_pin

REPO = Path(__file__).parents[2]
PINNED = REPO / "src" / "homebrew" / "authoring" / "domain" / "dnd_reference.json"
DND_F767EDB = "f767edbc9f2a0b71a158cdd27803521d4ef2bafd"
REFERENCE = {
    "classes": ["cleric"],
    "labels": {"languages": {"common": "Загальна"}},
    "names": {"species": [["Ельф", "Elf"]], "subclass": [], "feat": [], "item": [], "background": []},
    "species": {"elf": {"name_en": "Elf", "languages": ["common", "elvish"]}},
    "spells": [["Благословення", "Bless"]],
}


def checkout(tmp_path: Path, reference: dict = REFERENCE) -> Path:
    """A dnd-sheet checkout with only `contract/dnd-reference.json`."""
    path = tmp_path / "dnd-sheet" / "contract" / "dnd-reference.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(reference, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return tmp_path / "dnd-sheet"


def git(path: Path, *command: str) -> str:
    found = subprocess.run(["git", "-C", str(path), *command], check=True, capture_output=True, text=True)
    return found.stdout.strip()


def test_the_pin_is_dnds_contract_reference_with_the_commit():
    """The pinned `dnd_reference.json` is dnd's `contract/dnd-reference.json` (the byte copy in `contract/`) and the
    dnd-sheet commit it was taken at, nothing else."""
    pinned = json.loads(PINNED.read_text(encoding="utf-8"))
    contract = json.loads((repo_contract_dir() / "dnd-reference.json").read_text(encoding="utf-8"))

    assert pinned.pop("dnd_sheet_commit") == DND_F767EDB
    assert pinned == contract


def test_build_adds_the_commit_first(tmp_path: Path):
    built = dnd_pin.build(checkout(tmp_path), "abc123")

    assert list(built) == ["dnd_sheet_commit", "species", "names", "spells", "classes", "labels"]
    assert built == {"dnd_sheet_commit": "abc123", **REFERENCE}


def test_build_refuses_a_reference_without_a_part(tmp_path: Path):
    with pytest.raises(ValueError, match="spells"):
        dnd_pin.build(checkout(tmp_path, {key: value for key, value in REFERENCE.items() if key != "spells"}), "x")


def test_main_takes_the_commit_given(tmp_path: Path, monkeypatch):
    output = tmp_path / "out" / "dnd_reference.json"
    monkeypatch.setattr(dnd_pin, "OUTPUT", output)

    assert dnd_pin.main(["--dnd-sheet", str(checkout(tmp_path)), "--commit", "fedcba"]) == 0

    assert json.loads(output.read_text(encoding="utf-8")) == {"dnd_sheet_commit": "fedcba", **REFERENCE}


def test_main_takes_the_checkouts_commit_and_refuses_a_changed_reference(tmp_path: Path, monkeypatch):
    output = tmp_path / "out" / "dnd_reference.json"
    monkeypatch.setattr(dnd_pin, "OUTPUT", output)
    dnd_sheet = checkout(tmp_path)
    git(dnd_sheet, "init", "-q")
    git(dnd_sheet, "add", ".")
    git(dnd_sheet, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "reference")

    assert dnd_pin.main(["--dnd-sheet", str(dnd_sheet)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["dnd_sheet_commit"] == git(dnd_sheet, "rev-parse", "HEAD")

    (dnd_sheet / "contract" / "dnd-reference.json").write_text("{}\n", encoding="utf-8")
    output.unlink()
    assert dnd_pin.main(["--dnd-sheet", str(dnd_sheet)]) == 1
    assert not output.exists()
