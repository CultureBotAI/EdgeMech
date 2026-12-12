"""Test the EdgeMech v13 publisher overlay with synthetic citation streams, 2026-12-12."""

import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_volume55_bibliography_v13_20261212 import (  # noqa: E402
    WORK,
    as_tsv,
    native_title_words,
    project,
    rows_of,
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
