"""Test the EdgeMech v13 publisher overlay with synthetic citation streams, 2026-12-12."""

import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_volume55_bibliography_v13_20261212 import (  # noqa: E402
    EXPECTED_POSITIONS,
    WORK,
    PublisherArticle,
    as_tsv,
    native_title_words,
    project,
    rows_of,
    verify_cohort,
    verify_titles_and_year,
)


@pytest.fixture
def inputs():
    old, new = "10.5555/previous", "10.5555/addition"
    work = as_tsv(("doi", *WORK), [[old, "literal_only", "", "0", "0", "literal", ""]])
    columns = ("item_pointer", "pmid", "native_role", "v12_effective_doi",
               "v12_assignment_role", "v12_publisher_source_sha256")
    pointers = [f"/{r}/External links/literature/2" for r in [40, 13]]
    items = as_tsv(columns, [[p, "73", "bibliography", "", "", ""] for p in pointers])
    pubs = {"73": {"doi": new, "pmid": "73"}}
    positions = [{"pointer": p, "pmid": "73", "doi": new} for p in pointers]
    return work, items, pubs, positions


def test_repeated_native_items_do_not_duplicate_work(inputs):
    result = project(*inputs)
    works = rows_of(gzip.decompress(result["doi-lookup-v13.tsv.gz"]))
    items = rows_of(gzip.decompress(result["item-attributions-v13.tsv.gz"]))
    assert len(works) == 2
    assert works[0]["v13_pmid_only_bibliography_items"] == "2"
    assert works[0]["v12_membership"] == "outside_v12"
    assert works[1]["v13_membership"] == works[1]["v12_membership"] == "literal_only"
    assert [r["item_pointer"] for r in items] == [p["pointer"] for p in inputs[3]]
    assert all(r["v12_effective_doi"] == "" and r["v13_effective_doi"] == works[0]["doi"]
               for r in items)


def test_missing_native_position_is_rejected(inputs):
    works, items, pubs, positions = inputs
    with pytest.raises(ValueError, match="Incomplete target work or item set"):
        project(works, items, pubs, positions[:1])


def test_existing_pmid_on_another_work_is_rejected(inputs):
    works, items, pubs, positions = inputs
    conflict = works.replace(b"literal_only\t\t", b"literal_only\t73\t")
    with pytest.raises(ValueError, match="Target PMID already belongs"):
        project(conflict, items, pubs, positions)


def test_indexed_delta_spelling_keeps_adjacent_words():
    assert native_title_words("The Δword") == native_title_words("[The Deltaword].")
    assert native_title_words("The Δword") != native_title_words("The word")


def test_omitted_configured_work_is_rejected():
    specs = [{"pmid": p} for p in EXPECTED_POSITIONS]
    verify_cohort(specs)
    with pytest.raises(ValueError, match="fixed three-PMID cohort"):
        verify_cohort(specs[:2])


def test_table_pilot_pins_unrelated_predecessor_bytes_and_all_target_rows(inputs):
    works, items, pubs, positions = inputs
    control = json.loads(project(works, items, pubs, positions, "73")["verified-table-pilot.json"])
    changed = works.replace(b"10.5555/previous", b"10.5555/other")
    substituted = json.loads(project(changed, items, pubs, positions, "73")["verified-table-pilot.json"])
    assert control["work_tsv"] == substituted["work_tsv"]
    assert control["predecessor_work_sha256"] != substituted["predecessor_work_sha256"]
    assert len(rows_of(control["work_tsv"].encode())) == 1
    assert [r["item_pointer"] for r in rows_of(control["items_tsv"].encode())] == [
        p["pointer"] for p in positions]


def test_translated_title_can_differ_but_english_title_and_year_must_agree():
    source = (b'<meta name="citation_title" xml:lang="en" content="Indexed title">'
              b'<meta name="citation_title" xml:lang="cn" content="Translation">'
              b'<meta name="citation_date" content="2015-07-15">')
    verify_titles_and_year(PublisherArticle(source), "Indexed title", "2015")
    extra = b'<meta name="citation_title" xml:lang="en" content="Other">'
    with pytest.raises(ValueError, match="titles differ"):
        verify_titles_and_year(PublisherArticle(source + extra), "Indexed title", "2015")
    with pytest.raises(ValueError, match="years differ"):
        verify_titles_and_year(PublisherArticle(source), "Indexed title", "2016")
