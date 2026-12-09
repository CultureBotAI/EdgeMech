"""Regressions for applying only reviewed, disjoint designation citation owners."""

import importlib
import sqlite3
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("assign_verified_assembly_designation_citations_20261209")


@pytest.fixture
def sample(audit, monkeypatch):
    common = dict(
        ordinal=3,
        occurrence_id="o3",
        row_sha256="r3",
        native_row=2,
        native_lpsn="9",
        released_lpsn="5",
        assembly="GCF_1.1",
    )
    raw_candidate = dict(
        raw_index=1, shared_designation_tokens=["TEST"], shared_deposit_tokens=["COL 10"]
    )
    row = dict(
        common,
        held_in_join_policy=False,
        native_bacdive_id="4",
        native_bacdive_id_class="single_decimal_bacdive_id",
        raw_record_candidates=[raw_candidate],
    )
    mention = dict(
        pointer="/1/Reference/0/doi",
        role="reference_doi",
        literal="10.1/test",
        normalized_doi="10.1/test",
        reference_pointer="/1/Reference/0",
        reference_id="5",
        resource_type="unclassified_by_inventory",
        span=[0, 9],
    )
    decision = dict(
        common,
        decision=audit.ACCEPT,
        hold_reasons=[],
        raw_index=1,
        bacdive_id=4,
        literal_designation="TEST",
        matching_raw_designation_and_deposit_indices=[1],
        native_type_has_designation=True,
        native_type_matching_deposits=["COL 10"],
        released_type_has_designation=False,
        released_type_matching_deposits=[],
        shared_collection_deposits=["COL 10"],
        source_mentions=[mention],
        gtdb_metadata_source=["bacterial.tsv.gz", 1],
    )
    record = dict(
        bacdive_id=4, raw_index=1, typed_mentions=[dict(mention, reference_title="original title")]
    )
    with sqlite3.connect(":memory:") as db:
        db.execute("create table records(record_index integer, bacdive_id integer)")
        db.execute("insert into records values(1,4)")
        monkeypatch.setattr(audit, "release_source", lambda reader, row: "verified-source")
        yield row, decision, record, SimpleNamespace(db=db)


def test_saves_record_owner_without_issuing_scientific_judgment(audit, sample):
    result = audit.bind(*sample)
    assert (result["ordinal"], result["occurrence_id"], result["source_record"]) == (
        3,
        "o3",
        "verified-source",
    )
    assert result["citation_record_indices"] == [1]
    assert result["released_gss_type_has_designation_and_shared_deposit"] is False


@pytest.mark.parametrize(
    "deposits,expected", [(["COL 10"], True), (["COL 20"], False), ([], False)]
)
def test_release_type_needs_the_same_deposit(audit, sample, deposits, expected):
    sample[1].update(released_type_has_designation=True, released_type_matching_deposits=deposits)
    assert audit.bind(*sample)["released_gss_type_has_designation_and_shared_deposit"] is expected


@pytest.mark.parametrize(
    "change",
    ["hold", "second_owner", "wrong_pointer", "duplicate_mention", "different_row", "no_deposit"],
)
def test_wrong_evidence_is_withheld(audit, sample, change):
    row, decision, record, reader = sample
    if change == "hold":
        decision["decision"] = "hold"
    elif change == "second_owner":
        decision["matching_raw_designation_and_deposit_indices"].append(2)
    elif change == "wrong_pointer":
        decision["source_mentions"][0] = dict(
            decision["source_mentions"][0], pointer="/2/Reference/0/doi"
        )
    elif change == "duplicate_mention":
        decision["source_mentions"].append(deepcopy(decision["source_mentions"][0]))
    elif change == "different_row":
        row["row_sha256"] = "other"
    else:
        decision["native_type_matching_deposits"] = ["COL 20"]
    with pytest.raises(ValueError):
        audit.bind(row, decision, record, reader)


def test_overlay_rejects_reused_ordinal_or_occurrence_id_and_conflicting_record(audit):
    rows, records = {1: {"occurrence_id": "o1"}}, {1: {"mentions": ["first"]}}
    with pytest.raises(ValueError, match="already"):
        audit.add_layer(rows, records, rows, records)
    with pytest.raises(ValueError, match="Duplicate"):
        audit.add_layer(rows, records, {2: rows[1]}, {})
    with pytest.raises(ValueError, match="Shared"):
        audit.add_layer(rows, records, {2: {"occurrence_id": "o2"}}, {1: {"mentions": []}})
    combined, raw = audit.add_layer(rows, records, {2: {"occurrence_id": "o2"}}, records)
    assert len(combined) == 2 and raw == records
