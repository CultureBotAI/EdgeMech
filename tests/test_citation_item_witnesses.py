"""Cover occurrence choice and the source role of literal and attributed identifiers."""

import sys
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from join_portable_doi_census_20261211 import SNAPSHOTS, external_item_decisions  # noqa: E402
from locate_bacdive_citation_items_20261212 import locate  # noqa: E402


def test_doi_on_two_records_and_one_unresolved_item():
    key = "10.1000/example"
    rows = [
        (key, "reference_doi", 3, 22, "/3/Reference/0", "/3/Reference/0/doi~1url",
         key, 0, len(key), "", "", "91", (4, "first-22")),
        (key, "record_numbered_title", 5, None, "/5/Reference/1", "", "", None, None,
         "", "25", "802", None),
        ("", "record_pmid_only_bibliography", 3, 22, "/3/External links/literature", "", "",
         None, None, '{"Pubmed-ID":"29"}', "", "", None),
    ]
    records = {3: (22, 4, "first-22"), 5: (35, 7, "first-35")}
    cover = {key: dict(bacdive_id="22", eligible_ordinal="8", occurrence_id="chosen-22",
                       record_status="census")}
    seen = defaultdict(set)
    literal, title, unresolved = locate(rows, cover, records, seen)
    assert (literal.eligible_ordinal, literal.occurrence_id, literal.cover_status) == (8, "chosen-22", "census")
    assert (title.eligible_ordinal, title.occurrence_id, title.cover_status) == (7, "first-35", "other_record")
    assert title.doi_pointer == title.raw_doi_token == title.native_pmid_fields == ""
    assert title.attributed_pmid == "25"
    assert unresolved.doi == unresolved.attributed_pmid == ""
    assert (unresolved.cover_status, unresolved.eligible_ordinal) == ("unresolved", 4)
    assert seen == {(key, 22): {"reference_doi"}, (key, 35): {"record_numbered_title"}}


def test_mismatched_record_witness_rejected_before_selection():
    row = ("k", "bibliography_doi", 1, 7, "/1/External links/literature", "ptr",
           "token", 0, 5, "", "", "", (19, "wrong"))
    with pytest.raises(ValueError, match="release witness differs"):
        locate([row], {}, {1: (7, 19, "correct")}, defaultdict(set))


def test_conflicting_title_pmid_rejected_at_item_level():
    # One early work covers the numbered item and 505 bibliography items.
    lookup = [dict(doi="10.1000/early", external_pmid="1", pmid_only_numbered_reference_items="1",
                   pmid_only_bibliography_items="505", numbered_title_items="0")]
    native = []
    later = []
    for i in range(1827):
        role = "bibliography" if i else "reference"
        suffix = "External links/literature/0" if i else "Reference/0"
        record = f"/{i}"
        pointer = f"{record}/{suffix}"
        pmid = "1" if i < 506 else str(i)
        native.append(dict(item_pointer=pointer, raw_record_pointer=record, source_role=role, pmid=pmid))
        if i >= 506:
            later.append(dict(item_pointer=pointer, record_pointer=record, native_role=role,
                              pmid=pmid, v5_confirmed_doi=""))
    for i in range(3):
        lookup.append(dict(doi=f"10.1000/title-{i}", external_pmid="", numbered_title_items="1",
                           numbered_title_pointer=f"/{i}/Reference/1", numbered_title_attributed_pmid=str(i + 2)))
    snapshot = replace(SNAPSHOTS["task135"], assigned_bibliography=505)
    decisions, _ = external_item_decisions(lookup, native, later, snapshot)
    assert len(decisions) == 1830
    lookup[-1]["numbered_title_attributed_pmid"] = lookup[-2]["numbered_title_attributed_pmid"]
    with pytest.raises(ValueError, match="Ambiguous confirmed work for PMID"):
        external_item_decisions(lookup, native, later, snapshot)
