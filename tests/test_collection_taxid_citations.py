"""Check collection/target source and private pilot boundaries without the research corpus."""

import gzip
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from trace_collection_taxid_citations_20261211 import (  # noqa: E402
    cohort,
    identity_sets,
    summarize,
    verified_pilot,
)


def identity(ordinal):
    return dict(
        ordinal=ordinal,
        occurrence_id=f"occurrence-{ordinal}",
        row_sha256=f"row-{ordinal}",
        source="infores:bacdive",
    )


@pytest.mark.parametrize("column", ["ordinal", "row_sha256", "occurrence_id"])
def test_any_overlap_with_the_direct_physical_ledger_is_rejected(column):
    new, direct = identity(1), identity(2)
    assert cohort([new], identity_sets([direct]), False) == ([new], [])
    new[column] = direct[column]
    with pytest.raises(ValueError, match="overlap"):
        cohort([new], identity_sets([direct]), False)


def test_unresolved_collection_and_native_taxon_identifiers_have_distinct_roles():
    row = dict(
        ordinal=1,
        target="NCBITaxon:12",
        owners=[1, 2],
        deposit_citation_owners=[
            dict(resolution="partial", strict_doi=[], possible_doi=["paper"], strict_pmid=[]),
            dict(resolution="partial", strict_doi=[], possible_doi=[], strict_pmid=[]),
        ],
        strict_name_doi=[],
        strict_numeric_doi=[],
        strict_name_registry_doi=[],
        strict_name_pmid=[],
        strict_numeric_pmid=[],
        qualified_single_owner=False,
        contested_claim={},
    )
    raw = {"1": dict(record_doi_mentions=[dict(role="record_doi", normalized_doi="version")])}
    taxa = {
        "12": dict(
            nodes=[], merged=[{"redirect_target": "345"}], deleted=[], citations=[dict(cit_id="7")]
        )
    }
    citations = {"7": dict(doi_literals=[dict(key="paper")], medline_id="55", pubmed_id="0")}
    result = summarize([row], raw, taxa, citations, {}, {"paper"})
    counts = result["original_counts"]
    assert [
        counts[k] for k in ("strict_deposit_doi", "possible_deposit_doi", "native_taxon_doi")
    ] == [0, 1, 1]
    assert counts["native_medline_nonzero"] == 1 and not counts["native_pubmed_nonzero"]
    assert result["distinct_keys"]["record_typed_union"]["total"] == 0
    assert result["distinct_keys"]["record_doi"]["outside"] == 1
    assert result["native_status_by_original"] == {"merged": 1}
    assert counts["native_citation_without_qualified_field_doi"] == 1
    assert counts["native_citation_with_only_possible_deposit_doi_among_these_fields"] == 1
    for name_registry, fallback in (
        (["registry"], {}),
        ([], {"1": {"unique_rank_registry": ["registry"]}}),
    ):
        measured = summarize(
            [dict(row, strict_name_registry_doi=name_registry)],
            raw,
            taxa,
            citations,
            fallback,
            {"registry"},
        )
        assert measured["original_counts"]["native_citation_without_qualified_field_doi"] == 0
        assert (
            measured["original_counts"][
                "native_citation_with_only_possible_deposit_doi_among_these_fields"
            ]
            == 0
        )


def test_expansion_rejects_changed_bytes_or_permissive_pilot(tmp_path):
    pilot = tmp_path / "pilot"
    data = gzip.compress(b'{"genuine": true}')
    pilot.write_bytes(data)
    pilot.chmod(0o600)
    pin = hashlib.sha256(data).hexdigest()
    assert verified_pilot(pilot, pin) == {"genuine": True}
    with pytest.raises(ValueError, match="enrolled bytes"):
        verified_pilot(pilot, "0" * 64)
    pilot.chmod(0o644)
    with pytest.raises(ValueError, match="owned mode-0600"):
        verified_pilot(pilot, pin)


def test_catalog_uses_the_selected_record_and_preserves_duplicate_occurrences(
    tmp_path, monkeypatch
):
    import sqlite3

    import trace_collection_taxid_citations_20261211 as audit

    source = tmp_path / "catalog"
    with sqlite3.connect(source) as db:
        db.executescript(
            "CREATE TABLE records(record_index INTEGER PRIMARY KEY, bacdive_id INTEGER);"
            "CREATE TABLE doi_occurrences(record_index INTEGER, role TEXT, normalized_doi TEXT,"
            "pointer TEXT, start_char INTEGER, end_char INTEGER);"
            "INSERT INTO records VALUES(1,70),(2,71);"
            "INSERT INTO doi_occurrences VALUES(1,'reference_doi','x','/1/ref',0,1),"
            "(1,'reference_doi','x','/1/ref',3,4),(2,'bibliography_doi','z','/2/ext',0,1);"
        )
    monkeypatch.setattr(audit, "CATALOG", hashlib.sha256(source.read_bytes()).hexdigest())
    record = {"1": {}}
    audit.add_record_mentions(source, record, {1: 70})
    assert [m["start_char"] for m in record["1"]["record_doi_mentions"]] == [0, 3]
    with pytest.raises(ValueError, match="different BacDive identifier"):
        audit.add_record_mentions(source, {"1": {}}, {1: 71})
