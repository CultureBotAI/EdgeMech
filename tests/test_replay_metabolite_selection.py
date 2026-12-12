"""Exercise the release selector and pin boundary with synthetic, local files."""

import importlib
import re
from hashlib import sha256
from pathlib import Path

import pytest


@pytest.fixture
def driver(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("replay_metabolite_selection_20261212")


def test_predicate_or_exact_triple_with_source_in_column_five(tmp_path, driver):
    selectors = tmp_path / "selectors.tsv"
    selectors.write_text("*\tterm:p\t*\nS.1\tterm:q\tC:1\n")
    pattern = re.compile(driver.edge_pattern(driver.selections(selectors)))
    for subject, predicate, obj, source, expected in [
        ("s", "term:p", "x", "infores:bacdive", True),
        ("", "term:p", "x", "infores:bacdive", True),
        ("s", "term:p", "", "infores:bacdive", True),
        ("", "term:q", "C:1", "infores:bacdive", False),
        ("S.1", "term:q", "C:1", "infores:bacdive", True),
        ("SX1", "term:q", "C:1", "infores:bacdive", False),
        ("S.1", "term:q", "C:10", "infores:bacdive", False),
        ("s", "term:p1", "x", "infores:bacdive", False),
        ("s", "term:p", "x", "infores:other", False),
    ]:
        row = "\t".join([subject, predicate, obj, "relation", source, "infores:bacdive", ""])
        assert bool(pattern.match(row)) == expected


@pytest.mark.parametrize(
    "text", ["", "s\tp\n", "*\tp\to\n", "s\t*\to\n", "s|x\tp\to", "s\tp\to\ns\tp\to\n"]
)
def test_reject_invalid_selectors(tmp_path, driver, text):
    selectors = tmp_path / "selectors.tsv"
    selectors.write_text(text)
    with pytest.raises(ValueError):
        driver.selections(selectors)


def test_require_digest_of_manifest_and_every_used_member(tmp_path, driver):
    member = tmp_path / "input"
    member.write_bytes(b"release\n")
    pin = sha256(member.read_bytes()).hexdigest()
    manifest = tmp_path / "INPUTS.sha256"
    manifest.write_text(f"{pin}  {member.name}\n")
    anchor = sha256(manifest.read_bytes()).hexdigest()
    assert driver.verify_files(manifest, anchor, [member]) == {member.resolve(): pin}
    with pytest.raises(ValueError, match="manifest digest"):
        driver.verify_files(manifest, "0" * 64, [member])
    with pytest.raises(ValueError, match="input pin"):
        driver.verify_files(manifest, anchor, [tmp_path / "unlisted"])
    member.write_bytes(b"changed\n")
    with pytest.raises(ValueError, match="input pin"):
        driver.verify_files(manifest, anchor, [member])
