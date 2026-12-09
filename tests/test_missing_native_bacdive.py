"""Exercise bounded identity matches and missing-field ownership, EdgeMech #465, 2026-12-09."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("lookup_missing_native_bacdive_20261209")


def test_identity_fields_keep_list_pointer_and_version(audit):
    raw = {
        "General": {"DSM-Number": 88},
        "Name and taxonomic classification": [
            {"species": "Genus species", "strain designation": "A, B"}
        ],
        "External links": [{"culture collection no.": "DSM 88, ABC 123"}],
        "Sequence information": {"a/b": [{"acc": "first GCA_123456789.2, then GCA_123456789.1."}]},
    }
    fields = audit.raw_identity(raw, 42)
    assert ("deposit", "/42/External links/0/culture collection no.", "ABC 123", None) in fields
    assert (
        "designation",
        "/42/Name and taxonomic classification/0/strain designation",
        "A",
        None,
    ) in fields
    assert ("sequence", "/42/Sequence information/a~1b/0/acc", "GCA_123456789.2", (6, 21)) in fields
    assert (
        "sequence",
        "/42/Sequence information/a~1b/0/acc",
        "GCA_123456789.1",
        (28, 43),
    ) in fields


def check(audit, **parts):
    target = {
        "source_tokens": {"DSM 88", "ABC 123", "RF4"},
        "names": {"Genus species"},
        "native_name": "Genus species",
        "seq": {"GCA_123456789.2", "SAMN12345"},
        "strain": "RF4",
    }
    target["folded"] = {
        audit.near(s) for s in {*target["source_tokens"], *target["names"], *target["seq"]}
    }
    target["folded"].add(audit.near("GCA_123456789"))
    fields = [(kind, "/ptr", token, None) for kind, values in parts.items() for token in values]
    return audit.candidate(target, fields, 12, 100)


@pytest.mark.parametrize(
    "parts",
    [
        {"species": ["Genus species"]},
        {"designation": ["Rf4"], "species": ["Other species"]},
    ],
)
def test_spelling_or_taxon_alone_does_not_assign_citations(audit, parts):
    item = check(audit, **parts)
    assert item["matches"]
    assert audit.disposition([item]) == ("no_corroborated_raw_record", None)


def test_competing_owner_blocks_unique_deposit(audit):
    one = check(
        audit, deposit=["ABC 123", "DSM 88"], designation=["RF4"], species=["Genus species"]
    )
    assert audit.disposition([one]) == (audit.CONFIRMED, one)
    competitor = check(audit, deposit=["ABC 123"], species=["Other genus"])
    assert audit.disposition([one, competitor]) == ("multiple_plausible_records", None)
    alternate = check(audit, deposit=["DSM-88"], species=["Genus species"])
    assert audit.disposition([one, alternate]) == ("multiple_plausible_records", None)


def test_conflicting_collection_blocks_association(audit):
    conflict = check(
        audit, deposit=["ABC 123", "DSM 89"], designation=["RF4"], species=["Genus species"]
    )
    assert conflict["conflicting_raw_deposits"] == ["DSM 89"]
    assert audit.disposition([conflict]) == ("insufficient_identity_evidence", None)


def test_strain_without_two_independent_collection_codes_is_held(audit):
    base = {"species": ["Genus species"], "designation": ["RF4"]}
    assert audit.disposition([check(audit, **base)])[0] == "insufficient_identity_evidence"
    assert (
        audit.disposition([check(audit, **base, sequence=["GCA_123456789.2"])])[0]
        == "insufficient_identity_evidence"
    )
    assert (
        audit.disposition([check(audit, **base, sequence=["GCA_123456789.1"])])[0]
        == "insufficient_identity_evidence"
    )


def test_different_version_is_preserved_as_a_candidate(audit):
    record = check(audit, sequence=["GCA_123456789.1"])
    assert record["plausible"] and not record["qualified"] and not record["matches"][0]["exact"]


def test_can_select_a_single_positive_or_default_negative_but_never_filter_full(audit):
    rows = [{"ordinal": audit.CANARY}, {"ordinal": audit.POSITIVE}]
    assert audit.select_phase(rows, "canary", None) == [rows[0]]
    assert audit.select_phase(rows, "canary", audit.POSITIVE) == [rows[1]]
    assert audit.select_phase(rows, "full", None) == rows
    with pytest.raises(ValueError):
        audit.select_phase(rows, "full", audit.POSITIVE)


def test_positive_control_rejects_different_owner_and_missing_role(audit):
    owner = {"raw_index": 55411, "bacdive_id": 132494}
    bibliography = dict(
        owner,
        typed_mentions=[
            {"role": role}
            for role in ["record_doi", *["reference_doi"] * 4, *["bibliography_doi"] * 3]
        ],
    )
    audit.check_positive(owner, bibliography)
    with pytest.raises(ValueError):
        audit.check_positive(dict(owner, raw_index=1), bibliography)
    bibliography["typed_mentions"].pop()
    with pytest.raises(ValueError):
        audit.check_positive(owner, bibliography)
