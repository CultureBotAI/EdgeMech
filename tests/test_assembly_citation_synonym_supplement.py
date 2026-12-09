"""Check the restricted native synonym/deposit route and immutable base assignment boundary."""

import importlib
import stat
from pathlib import Path

import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("supplement_assembly_citation_routes_20261209")


def test_frozen_synonym_must_reach_the_released_subspecies(module):
    case = module.CASES[module.SR4]
    target = {
        "record_no": "70447",
        "record_lnk": "",
        "status": "correct name",
        "subsp_epithet": "thermohydrosulfuricus",
    }
    native = {"record_no": "782509", "record_lnk": "70447", "status": "VP; synonym"}
    gss = {"782509": native, "70447": target}
    assert module.check_taxon(case, gss)["accepted_record"] == "70447"
    native["record_lnk"] = ""
    with pytest.raises(ValueError, match="GSS"):
        module.check_taxon(case, gss)


@pytest.mark.parametrize(
    "designation,deposits,valid",
    [
        ("JW200", "DSM 2246, ATCC 31550, VKM B-1835", True),
        ("JW201", "DSM 2246, ATCC 31550", False),
        ("JW200", "DSM 2246", False),
        ("JW200", "DSM 22460, ATCC 31550", False),
    ],
)
def test_spacing_exception_requires_two_exact_deposits(module, designation, deposits, valid):
    case = module.CASES[module.JW200]
    raw = {
        "Name and taxonomic classification": {"strain designation": designation},
        "External links": {"culture collection no.": deposits},
    }
    native = "ATCC 31550; DSM 2246; JW 200"
    if valid:
        result = module.verified_raw_identity(case, raw, native)["reviewed_designation"]
        assert result["literal"] == "JW200" and result["original_and_ncbi"] == "JW 200"
    else:
        with pytest.raises(ValueError, match="deposit or designation"):
            module.verified_raw_identity(case, raw, native)


def test_preexisting_occurrence_cannot_be_counted_again(module):
    base = {"release_occurrences": [{"ordinal": module.SR4}], "bacdive_source_records": []}
    with pytest.raises(ValueError, match="already has a v4 occurrence"):
        module.differential(base, {}, {module.SR4: {}}, {})


def test_overlay_does_not_change_a_preexisting_raw_record(module):
    base = {
        "release_occurrences": [],
        "bacdive_source_records": [{"raw_index": 10, "bacdive_id": 7}],
    }
    with pytest.raises(ValueError, match="Conflicting source record"):
        module.differential(base, {}, {module.SR4: {}}, {10: {"raw_index": 10, "bacdive_id": 8}})


@pytest.mark.parametrize("mode", [0o640, 0o644])
def test_preexisting_readable_output_is_refused_and_preserved(module, tmp_path, mode):
    path = tmp_path / "supplement.json"
    path.write_bytes(b"identical")
    path.chmod(mode)
    before = path.stat()
    with pytest.raises(ValueError, match="private regular file"):
        module.save_verified_private(path, b"identical")
    after = path.stat()
    assert (after.st_ino, after.st_mode, after.st_mtime_ns) == (
        before.st_ino,
        before.st_mode,
        before.st_mtime_ns,
    )
    assert path.read_bytes() == b"identical"


def test_new_and_identical_private_outputs_are_accepted(module, tmp_path):
    path = tmp_path / "supplement.json"
    module.save_verified_private(path, b"identical")
    before = path.stat()
    module.save_verified_private(path, b"identical")
    assert path.stat().st_ino == before.st_ino
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
