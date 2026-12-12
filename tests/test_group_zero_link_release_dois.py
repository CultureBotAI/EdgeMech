import importlib
import io
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("group_zero_link_release_dois_20261212")


@pytest.mark.parametrize(
    "change", ["none", "predicate", "source", "extra_doi", "row", "member", "absent"]
)
def test_original_digest_and_entire_doi_cell(audit, change):
    predicate = "Y" if change == "predicate" else "X"
    source = "other" if change == "source" else "infores:bacdive"
    cell = "doi:10.1234/key" + (
        "|doi:10.1234/other" if change == "extra_doi" else "|https://example.test/strain"
    )
    row = f"{predicate}\t{source}\t{cell}\n".encode()
    data = b"predicate\tprimary_knowledge_source\tpublications\n" + row
    originals = {
        2 if change == "absent" else 1: {
            "predicate": "X",
            "doi": "10.1234/key",
            "row_sha256": "changed" if change == "row" else audit.digest(row),
        }
    }
    pin = "different" if change == "member" else audit.digest(data)
    if change == "none":
        audit.raw_matches(io.BytesIO(data), originals, pin)
    else:
        with pytest.raises(ValueError, match="Physical assertion|Release identity"):
            audit.raw_matches(io.BytesIO(data), originals, pin)


def test_distinct_works_across_groups_shared_owners_and_census(audit):
    groups = {
        ("infores:bacdive", name): {
            "eligible": 100,
            "authored": 1,
            "historical": 2,
            "authored_and_historical": 1,
            "public_report_only": 0,
            "documented_or_reported": 2,
            "outside_documented_or_reported": 98,
        }
        for name in ("p", "q")
    }
    works = {
        "x": {"release_originals": 3, "raw_med_status": "verified_abstract"},
        "y": {"release_originals": 1, "raw_med_status": "doi_absent_from_med_index"},
    }
    originals = {
        n: {"occurrence_id": f"urn:{n}", "row_sha256": str(n), "predicate": p, "doi": w}
        for n, p, w in [(1, "p", "x"), (2, "p", "x"), (3, "q", "x"), (4, "q", "y")]
    }
    by_work = {
        "x": {"one_compatible_numbered_reference": 2, "two_compatible_numbered_references": 1},
        "y": {"one_compatible_numbered_reference": 1, "two_compatible_numbered_references": 0},
    }
    owners = {1: 1, 2: 2, 3: 1, 4: 1}
    p, q = audit.summarize(originals, works, owners, {3: ("urn:3", "3")}, groups, by_work)
    assert (p["physical_originals"], p["doi_works"], p["two_numbered_owner_originals"]) == (2, 1, 1)
    assert (
        q["doi_works"],
        q["raw_med_works"],
        q["raw_med_originals"],
        q["selected_in_census"],
    ) == (2, 1, 1, 1)
    with pytest.raises(ValueError, match="physical identity"):
        audit.summarize(originals, works, owners, {3: ("urn:1", "3")}, groups, by_work)
    with pytest.raises(ValueError, match="Work multiplicity"):
        audit.summarize(originals, works, {**owners, 2: 1}, {}, groups, by_work)
