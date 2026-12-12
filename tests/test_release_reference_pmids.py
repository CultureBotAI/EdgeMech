import gzip
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_release_reference_pmids_20261212")


DOI = "10.1000/demo"


def pos(audit, slot, state, pmids, **changes):
    row = {
        "doi": DOI,
        "role": "reference_doi",
        "record_index": "11",
        "bacdive_id": "100",
        "item_pointer": f"/11/Reference/{slot}",
        "doi_pointer": f"/11/Reference/{slot}/doi~1url",
        "reference_id": str(slot + 100),
        "raw_reference_id_json": str(slot + 100),
        "raw_doi_token": DOI,
        "start_char": 0,
        "end_char": len(DOI),
        "pair_status": state,
        "valid_pmids_json": audit.compact(pmids),
        "pmid_fields_json": audit.compact({"pubmed": int(pmids[0])} if pmids else {}),
    }
    return {**row, **changes}


def test_do_not_lend_pmids_between_numbers_or_external_bibliographies(audit):
    missing = pos(audit, 1, "missing_pmid", [])
    paired = pos(audit, 2, "paired", ["42"])
    bibliography = pos(audit, 3, "paired", ["77"], role="bibliography_doi", reference_id="")
    items, keys = audit.positions(
        gzip.compress(audit.table([missing, paired, bibliography])), {DOI}
    )
    assert keys[DOI] == {"42"}
    refs = [("/11/Reference/1", "101")]
    state, comparison, output = audit.classify(
        DOI, "11", refs, items, {(DOI, "42"): ("DOI_MATCH", DOI)}
    )
    assert (state, comparison, output[0]["med"]) == ("missing_pmid", "missing_pmid", [])
    with pytest.raises(ValueError, match="no exact numbered DOI"):
        audit.classify(DOI, "11", [("/11/Reference/1", "102")], items, {})
    with pytest.raises(ValueError, match="same-record"):
        audit.classify(DOI, "12", refs, items, {})


def test_distinct_reference_evidence_and_mixed_states(audit):
    rows = [
        pos(audit, i, s, p)
        for i, s, p in [
            (0, "paired", ["42"]),
            (1, "paired", ["42"]),
            (2, "paired", ["88"]),
            (3, "withheld_multiple_dois", ["42"]),
            (4, "invalid_pmid", []),
            (5, "paired_with_invalid", ["42"]),
        ]
    ]
    rows[4]["pmid_fields_json"] = '{"pubmed":"bad"}'
    items, _ = audit.positions(gzip.compress(audit.table(rows)), {DOI})
    med = {(DOI, "42"): ("DOI_MATCH", DOI), (DOI, "88"): ("PMID_NOT_RETURNED", None)}
    refs = [(r["item_pointer"], r["reference_id"]) for r in rows]
    a, b, e = audit.classify(DOI, "11", refs[:2], items, med)
    assert (a, b, len(e)) == ("paired", "DOI_MATCH", 2)
    assert (
        audit.classify(DOI, "11", [refs[0], refs[2]], items, med)[:2]
        == ("mixed_reference_outcomes",) * 2
    )
    for index, state in [(3, "withheld_multiple_dois"), (4, "invalid_pmid")]:
        a, b, e = audit.classify(DOI, "11", [refs[index]], items, med)
        assert (a, b, e[0]["med"]) == (state, state, [])
    assert audit.classify(DOI, "11", [refs[5]], items, med)[:2] == (
        "paired_with_invalid",
        "DOI_MATCH",
    )
    assert audit.classify(DOI, "11", [refs[0]], items, {})[1] == "NO_RETAINED_MED_PAIR"


def test_duplicate_source_occurrence_cannot_inflate_item_count(audit):
    one = pos(audit, 1, "paired", ["1"])
    blob = gzip.compress(audit.table([one, one]))
    with pytest.raises(ValueError, match="duplicate"):
        audit.positions(blob, {DOI})
    items, _ = audit.positions(gzip.compress(audit.table([one])), {DOI})
    ref = (one["item_pointer"], one["reference_id"])
    with pytest.raises(ValueError, match="duplicate numbered item"):
        audit.classify(DOI, "11", [ref, ref], items, {})


@pytest.mark.parametrize(
    "changes",
    [
        {"doi_pointer": "/11/Reference/1/other"},
        {"raw_reference_id_json": "102"},
        {"valid_pmids_json": "[]"},
    ],
)
def test_raw_reference_identity_and_paired_evidence_are_checked(audit, changes):
    row = pos(audit, 1, "paired", ["1"], **changes)
    with pytest.raises(ValueError):
        audit.positions(gzip.compress(audit.table([row])), {DOI})


def test_physical_triple_and_census_intersection_must_agree(audit):
    physical = [(1, "urn", "sha", DOI, "/11", "matched_unique_position")]
    source = [(1, DOI, "sha", "urn", "enumerated", [("/11/Reference/1", "101")])]
    one = pos(audit, 1, "missing_pmid", [])
    items, _ = audit.positions(gzip.compress(audit.table([one])), {DOI})
    with pytest.raises(ValueError, match="Unequal physical"):
        audit.write_comparison(physical, [], items, {}, {}, {}, {DOI: set()}, True)
    with pytest.raises(ValueError, match="Physical original and owner"):
        audit.write_comparison(
            physical,
            [(1, DOI, "stale", "urn", *source[0][4:])],
            items,
            {},
            {},
            {},
            {DOI: set()},
            True,
        )
    with pytest.raises(ValueError, match="Dated census identity"):
        audit.write_comparison(
            physical, source, items, {}, {1: ("other", "sha", "authored")}, {}, {DOI: set()}, True
        )
