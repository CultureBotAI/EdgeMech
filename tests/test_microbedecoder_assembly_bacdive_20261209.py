"""Protect immutable source coordinates and the boundary between strain and paper evidence."""

import importlib
import re
import sqlite3
import zlib
from pathlib import Path
from types import SimpleNamespace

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
    for ordinal in (7702178, 8143194, 16788016, 16880055):
        assert (
            parser.parse_args([*args, "--canary-ordinal", str(ordinal)]).canary_ordinal == ordinal
        )
    with pytest.raises(SystemExit) as exc:
        parser.parse_args([*args, "--canary-ordinal", "7702179"])
    assert exc.value.code == 2


def test_standalone_canary_binds_bytes_and_native_source_without_changing_other_plans(
    pilot, tmp_path, monkeypatch
):
    planner = importlib.import_module("plan_microbedecoder_assembly_locators_20261209")
    csv = tmp_path / "source.csv"
    csv.write_bytes(b"LPSN_ID,GTDB_ID,BacDive_ID,Strain\n10,RS_GCF_1.1,21,A\n20,RS_GCF_2.1,42,B\n")
    source_sha = planner.digest(csv.read_bytes())
    monkeypatch.setattr(planner, "CSV_SHA", source_sha)
    monkeypatch.setattr(planner, "RECORD", re.compile(rf"sha256:{source_sha}#record=([1-9][0-9]*)"))
    monkeypatch.setattr(planner, "CANARY_SOURCES", {1: (2, "42"), 2: (1, "21")})
    header = b"subject\tpredicate\tobject\tprimary_knowledge_source\tsource_record\tpublications\n"
    # Reverse the native order in the release so the two ordinals cannot stand in for each other.
    lines = [
        (
            f"lpsn:{n * 10}\tbiolink:close_match\tncbi.assembly:GCF_{n}.1\t"
            f"infores:microbedecoder\tsha256:{source_sha}#record={n}\t\n"
        ).encode()
        for n in (2, 1)
    ]
    edges = tmp_path / "edges.tsv"
    edges.write_bytes(header + b"".join(lines))
    member = planner.digest(edges.read_bytes())
    monkeypatch.setattr(planner, "MEMBER", member)
    monkeypatch.setattr(planner, "RELEASE_ROWS", 2)
    bits = bytes([3])
    bitmap = tmp_path / "scope.z"
    bitmap.write_bytes(zlib.compress(bits))
    manifest = tmp_path / "selected-scope-manifest.json"
    manifest.write_bytes(
        planner.encoded(
            {
                "release_manifest_sha256": planner.RELEASE,
                "edge_member_sha256": member,
                "occurrences": 2,
                "partitions": [
                    {
                        "index": 0,
                        "first": 1,
                        "last": 2,
                        "file": bitmap.name,
                        "sha256": planner.digest(bitmap.read_bytes()),
                        "bitmap_sha256": planner.digest(bits),
                    }
                ],
            }
        )
    )
    monkeypatch.setattr(planner, "SCOPE", planner.digest(manifest.read_bytes()))
    policy = tmp_path / "policy.json"
    policy.write_bytes(
        planner.encoded({"source_sha256": source_sha, "source_records": 2, "decisions": []})
    )
    monkeypatch.setattr(planner, "POLICY", planner.digest(policy.read_bytes()))

    args = SimpleNamespace(
        scope=tmp_path, edges=edges, microbedecoder=csv, join_policy=policy, phase="canary"
    )
    for ordinal, native in ((1, 2), (2, 1)):
        args.canary_ordinal = ordinal
        report = planner.plan(args, include_canary_binding=True)
        row_hash = planner.digest(lines[ordinal - 1])
        assert report.pop("observed_occurrence") == {
            "ordinal": ordinal,
            "row_sha256": row_hash,
            "release_manifest_sha256": planner.RELEASE,
            "occurrence_id": planner.occurrence_id(
                manifest_sha256=planner.RELEASE,
                member="merged-kg_edges.tsv",
                member_sha256=member,
                row_number=ordinal,
                row_sha256=row_hash,
            ),
            "source_record": f"sha256:{source_sha}#record={native}",
            "native_row": native,
            "reported_bacdive_id": 21 * native,
            "lpsn": f"lpsn:{10 * native}",
            "assembly": f"ncbi.assembly:GCF_{native}.1",
        }
        assert report == planner.plan(args)
    args.phase = "full"
    full = planner.plan(args, include_canary_binding=True)
    assert full == planner.plan(args)
    assert "observed_occurrence" not in full
    assert full["counts"]["eligible"] == 2
