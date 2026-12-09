"""Check raw-record multiplicity, per-assembly corroboration and citation roles."""

import importlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize(
    "position,replacement",
    [
        (0, 7702179),
        (1, "0" * 64),
        (2, 340),
        (3, "1"),
        (4, "GCF_000718005.2"),
        (5, 13191),
        (6, "NRRL B-2194"),
        (6, "DSM 40103; JCM 4014; NBRC 13344; NRRL B-2194; DSM 43889"),
    ],
)
def test_nrrl_correction_binds_original_row_and_deposits(cohort, position, replacement):
    inputs = [
        7702178,
        cohort.NRRL_ROW_SHA,
        339,
        "17238",
        "GCF_000718005.1",
        13192,
        "DSM 40103; JCM 4014; NBRC 13344; NRRL B-2194",
    ]
    cohort.verify_nrrl_source(*inputs)
    inputs[position] = replacement
    with pytest.raises(ValueError):
        cohort.verify_nrrl_source(*inputs)


def test_nrrl_synonym_names_do_not_substitute_for_strain_identity(cohort):
    name = {"species": "Actinoalloteichus cyanogriseus"}

    def raw(identifier, deposits):
        return {
            "General": {"BacDive-ID": identifier},
            "Name and taxonomic classification": name,
            "External links": {"culture collection no.": ", ".join(sorted(deposits))},
        }

    good, different = cohort.NRRL_DEPOSITS[13191], cohort.NRRL_DEPOSITS[13192]
    witnesses = {
        13191: cohort.nrrl_identity(raw(13191, good), 12948),
        13192: cohort.nrrl_identity(raw(13192, different), 12956),
    }
    indices = {13191: [12948], 13192: [12956]}
    decision = cohort.nrrl_correction(indices, witnesses)
    assert decision["corrected_bacdive_id"] == 13191
    assert decision["reported_record_identity"]["deposit_field_matches"] == {
        "/12956/External links/culture collection no.": sorted(different)
    }
    assert decision["corrected_record_identity"]["deposit_field_matches"] == {
        "/12948/External links/culture collection no.": sorted(good)
    }
    for identifier, deposits in [
        (13191, different),
        (13192, good),
        (13191, good | {"JCM 6095"}),
        (13191, good - {"DSM 40103"}),
    ]:
        with pytest.raises(ValueError, match="deposit identity"):
            cohort.nrrl_identity(raw(identifier, deposits), indices[identifier][0])
    for changed in [{13191: [12948, 13000], 13192: [12956]}, {13191: [12956], 13192: [12948]}]:
        with pytest.raises(ValueError, match="separate, unique"):
            cohort.nrrl_correction(changed, witnesses)


@pytest.fixture
def cohort(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("inventory_assembly_bacdive_citations_20261209")


def test_repeated_id_does_not_transfer_strain_or_paper_support(cohort, tmp_path, monkeypatch):
    # Two native rows share a unique raw record. A second ID is duplicated in the
    # download, a third is absent, and the fourth has only a database-record DOI.
    candidates = [
        (1, 30, "GCF_1.2", 42, "DSM 1"),
        (2, 31, "GCF_1.20", 42, "DSM 2"),
        (3, 32, "GCF_2.1", 65, "DSM 3"),
        (4, 33, "GCF_3.1", 72, "DSM 4"),
        (5, 34, "GCF_4.1", 80, "DSM 5"),
    ]

    def plan(args, *, on_candidate):
        for ordinal, native, assembly, bacdive, strain in candidates:
            on_candidate(ordinal, str(ordinal).encode(), native, "1", assembly, bacdive, strain)
        return {"counts": {}, "eligible_dispositions": {"single_decimal_bacdive_id": 5}}

    raw = [{"General": {"BacDive-ID": n}} for n in (42, 65, 65, 80)]
    raw[0].update(
        {
            "External links": [{"culture collection no.": "DSM 2"}],
            "Sequence information": {"a/b": "GCF_1.2"},
            "Name and taxonomic classification": [{"strain designation": "DSM 1"}],
            "Reference": [{"@id": 3, "doi/url": "10.1/X"}],
            "archive": "10.60712/SI-ID7.12",
            "note": "10.1/T",
            "invalid": "unresolved",
        }
    )
    raw[3]["record"] = "10.1/R"
    catalog, verdict = tmp_path / "catalog", tmp_path / "verified"
    with closing(sqlite3.connect(catalog)) as db:
        db.execute("create table records (record_index, bacdive_id)")
        db.executemany("insert into records values (?,?)", enumerate((42, 65, 65, 80)))
        db.execute(
            "create table doi_occurrences "
            "(pointer,role,raw_token,normalized_doi,start_char,end_char,"
            "reference_pointer,reference_id,record_index)"
        )
        db.executemany(
            "insert into doi_occurrences values (?,?,?,?,?,?,?,?,?)",
            [
                (
                    "/0/Reference/0/doi~1url",
                    "reference_doi",
                    "10.1/X",
                    "10.1/x",
                    0,
                    6,
                    "/0/Reference/0",
                    "3",
                    0,
                ),
                ("/0/note", "text_candidate", "10.1/T", "10.1/t", 0, 6, None, None, 0),
                (
                    "/0/archive",
                    "bibliography_doi",
                    "10.60712/SI-ID7.12",
                    "10.60712/si-id7.12",
                    0,
                    18,
                    None,
                    None,
                    0,
                ),
                ("/3/record", "record_doi", "10.1/R", "10.1/r", 0, 6, None, None, 3),
            ],
        )
        db.commit()
    catalog_hash = cohort.digest(catalog.read_bytes())
    verdict.write_text(
        json.dumps(
            dict(
                phase="full",
                verification="passed",
                raw_sha256=cohort.RAW,
                catalog_sha256=catalog_hash,
                malformed_doi_fields=[
                    {
                        "record_index": 0,
                        "bacdive_id": 42,
                        "pointer": "/0/invalid",
                        "raw_value": "unresolved",
                    }
                ],
            )
        )
    )
    monkeypatch.setattr(cohort, "CATALOG", catalog_hash)
    monkeypatch.setattr(cohort, "CATALOG_READBACK", cohort.digest(verdict.read_bytes()))
    monkeypatch.setattr(cohort, "plan", plan)
    monkeypatch.setattr(cohort, "iter_records", lambda path: enumerate(raw))
    args = SimpleNamespace(verifier_receipt=verdict, catalog=catalog, raw_bacdive=None)
    result = cohort.inventory(args)
    rows = result["release_occurrences"]
    assert [r["raw_record_indices"] for r in rows] == [[0], [0], [1, 2], [], [3]]
    assert rows[0]["occurrence_id"] != rows[1]["occurrence_id"]
    a, b = (r["strain_context"] for r in rows[:2])
    assert a["raw_sequence_block_assembly_pointers"] == ["/0/Sequence information/a~1b"]
    assert a["shared_deposit_tokens"] == []
    assert a["designation_field_matches"] == {
        "/0/Name and taxonomic classification/0/strain designation": ["DSM 1"]
    }
    assert b["raw_sequence_block_assembly_pointers"] == []
    assert b["deposit_field_matches"] == {"/0/External links/0/culture collection no.": ["DSM 2"]}
    assert all("strain_context" not in r for r in rows[2:4])
    assert [r["raw_record_resolution"] for r in rows[2:4]] == ["ambiguous", "absent"]
    assert result["counts"]["occurrences_with_typed_doi_on_reported_record"] == 2
    assert result["reported_record_reference_keys"] == result["citation_record_reference_keys"] == 2
    assert (
        result["reported_record_straininfo_dataset_keys"]
        == result["citation_record_straininfo_dataset_keys"]
        == 1
    )
    assert [r["citation_record_indices"] for r in rows] == [[0], [0], [], [], [3]]
    assert {m["resource_type"] for m in result["bacdive_source_records"][0]["typed_mentions"]} == {
        "straininfo_strain_dataset",
        "unclassified_by_inventory",
    }
    assert result["record_totals"] == {
        "native_ids_used_by_multiple_occurrences": 1,
        "referenced_raw_records": 4,
        "typed_mentions_by_role": {"reference_doi": 1, "record_doi": 1, "bibliography_doi": 1},
        "untyped_text_candidates": 1,
        "malformed_fields": 1,
    }
    assert (
        result["scientific_credit"]
        == result["calibration_credit"]
        == result["production_credit"]
        == 0
    )
    raw[0]["invalid"] = "changed"
    with pytest.raises(ValueError, match="Malformed DOI field"):
        cohort.inventory(args)
    raw[0]["invalid"] = "unresolved"
    raw[1]["General"]["BacDive-ID"] = 0
    with pytest.raises(ValueError, match="multiplicities"):
        cohort.inventory(args)


def test_corrected_join_requires_distinct_deposits_and_native_identity(cohort):
    def original(identifier, index, deposit, designation):
        raw = {
            "General": {"BacDive-ID": identifier},
            "External links": {"culture collection no.": deposit},
            "Name and taxonomic classification": {"strain designation": designation},
        }
        return cohort.verify_frozen_strain_identity(raw, index, "GCF_027923525.1")

    witnesses = {
        408: original(408, 488, "DSM 11985", "FR-12"),
        411: original(411, 497, "DSM 12489", "FR-11"),
    }
    indices = {408: [488], 411: [497]}
    result = cohort.fr12_correction(indices, "DSM 11985; FR-12", witnesses)
    assert result["reported_join"] == "contradicted"
    assert result["corrected_bacdive_id"] == 408
    assert result["independent_article_doi"] == "10.1099/ijsem.0.006067"
    with pytest.raises(ValueError, match="Frozen strain identifiers"):
        original(411, 497, "DSM 11985", "FR-12")
    with pytest.raises(ValueError, match="native source"):
        cohort.fr12_correction(indices, "DSM 12489; FR-11", witnesses)
    with pytest.raises(ValueError, match="separately identified"):
        cohort.fr12_correction({**indices, 408: [488, 498]}, "DSM 11985; FR-12", witnesses)
