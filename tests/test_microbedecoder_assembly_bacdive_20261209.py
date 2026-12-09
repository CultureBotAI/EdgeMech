"""Protect immutable source coordinates and the boundary between strain and paper evidence."""

import importlib
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_microbedecoder_assembly_bacdive_20261209")


def test_multiline_native_record_and_non_utf8_prefix(pilot, tmp_path, monkeypatch):
    csv = tmp_path / "source.csv"
    header = b"LPSN_ID,Genus,Species,Strain,GTDB_ID,BacDive_ID\r\n"
    preceding = b'1,G,S,"folded\r\nquoted\xe9 value",NA,NA\r\n'
    csv.write_bytes(header + 10901 * preceding + b"12054,G,S,C 2,RS_GCF_027571405.1,168903\r\n")
    monkeypatch.setattr(pilot, "CSV_SHA", pilot.digest(csv.read_bytes()))
    assert pilot.csv_identity(csv)["Strain"] == "C 2"


def test_assembly_requires_source_and_bacdive_designations_and_a_shared_deposit(pilot):
    source = dict(Strain="C 2; OBBP", Genus="A", Species="b")
    raw = {
        "Name and taxonomic classification": {"strain designation": "W, OBBP"},
        "External links": {"culture collection no.": "C 2"},
        "Sequence information": {"genome": "GCF_027571405.10"},
    }
    result = pilot.compare_identity(source, raw, "OBBP")
    assert result["exact_shared_designation_tokens"] == ["OBBP"]
    assert result["exact_assembly_in_raw_sequence_information"] == []
    for strain in ("C 2", "OBB", "OBBP2"):
        with pytest.raises(ValueError, match="corroboration"):
            pilot.compare_identity(source, raw, strain)
    raw["External links"] = {"culture collection no.": "C 20"}
    with pytest.raises(ValueError, match="corroboration"):
        pilot.compare_identity(source, raw, "OBBP")


def test_paper_keeps_original_pointer_reference_and_role(pilot):
    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE doi_occurrences (pointer,role,raw_token,normalized_doi,start_char,"
        "end_char,reference_pointer,reference_id,record_index)"
    )
    idx = pilot.RECORD_INDEX
    root = f"/{idx}/Reference/0"
    db.execute(
        "INSERT INTO doi_occurrences VALUES (?,?,?,?,?,?,?,?,?)",
        (root + "/doi~1url", "reference_doi", "10.1/A", "10.1/a", 4, 10, root, "2", idx),
    )
    raw = {"Reference": [{"@id": 2, "doi/url": "pre:10.1/A", "title": "Taxonomy database"}]}
    (mention,) = pilot.typed_mentions(db, raw)
    assert (mention["role"], mention["reference_title"]) == ("reference_doi", "Taxonomy database")
    raw["Reference"][0]["@id"] = 3
    with pytest.raises(ValueError, match="Reference ID"):
        pilot.typed_mentions(db, raw)


def test_direct_planner_requires_literal_version_namespace_and_single_id(pilot):
    plan = importlib.import_module("plan_microbedecoder_assembly_locators_20261209")
    assert plan.direct_token("RS_GCF_001.1, GB_GCA_002.2", "GCF_001.1")
    assert not plan.direct_token("RS_GCA_001.1", "GCA_001.1")
    assert not plan.direct_token("RS_GCF_001.10", "GCF_001.1")
    assert not plan.direct_token("RS_GCF_001", "GCF_001.1")
    assert plan.id_disposition("1") == "single_decimal_bacdive_id"
    for value in ("12,13", " 12", "0", "01", "12.0"):
        assert plan.id_disposition(value) == "non_single_decimal_bacdive_id"
    for value in ("", "NA"):
        assert plan.id_disposition(value) == "empty_bacdive_id"


@pytest.mark.parametrize(
    "module,extra",
    [
        ("plan_microbedecoder_assembly_locators_20261209", []),
        (
            "inventory_assembly_bacdive_citations_20261209",
            ["raw-bacdive", "catalog", "verifier-receipt"],
        ),
    ],
)
def test_cli_canary_selection_matches_the_frozen_source_rows(pilot, module, extra):
    parser = importlib.import_module(module).argument_parser()
    args = ["--phase", "canary"]
    for flag in ["scope", "edges", "microbedecoder", "join-policy", "out", *extra]:
        args.extend(["--" + flag, "fixture"])
    assert parser.parse_args(args).canary_ordinal == 8143194
    for ordinal in (7702178, 8143194, 16788016):
        assert (
            parser.parse_args([*args, "--canary-ordinal", str(ordinal)]).canary_ordinal == ordinal
        )
    with pytest.raises(SystemExit) as exc:
        parser.parse_args([*args, "--canary-ordinal", "7702179"])
    assert exc.value.code == 2
