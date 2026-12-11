"""Check bibliographic source scope and mixed cache states on small synthetic inputs."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_field_citation_library_20261211 import (  # noqa: E402
    best,
    bound_items,
    holdings,
    levels,
)


def test_availability_retains_both_kinds_and_separates_catalog_only():
    def item(key, state, kind):
        return dict(doi_alias_count=1, matching_dois=[key], state=state, kind=kind)

    rows = [item("a", "catalog_only", "pdf"), item("a", "verified_local_bytes", "abstract"),
            item("b", "verified_local_bytes", "pdf"), item("b", "verified_local_bytes", "abstract")]
    table = holdings(dict(host="m1", only_doi=None, roster_sha256="pin",
                          selected_roster_keys=84671, objects=rows), "m1", "pin")
    assert table["a"] == {"abstract", "catalog_only"}
    assert table["b"] == {"body", "abstract"}
    assert best(levels({"a"}, table)) == "abstract"
    assert best(levels({"b"}, table)) == "body"
    assert best(levels({"c"}, table)) == "unlisted"
    assert best(levels(set(), table)) == "no_field_doi"


def test_alternative_positions_retain_separate_numbered_sources():
    p = "/2/Reference/0"
    key = "10.1234/example"
    envelope = {"record_index": 2, "citation_items": {
        p: {"role": "reference_doi", "dois": [[p + "/doi~1url", key.upper(), key]]},
        "/2/External links/literature/0": {"role": "bibliography_doi", "dois": []}}}
    row = {"source_class": "multiple_entry", "candidates": [
        {"reference_bindings": [{"candidate_items": [p]}], "doi": [key]},
        {"reference_bindings": [{"candidate_items": ["/2/Reference/1"]}], "doi": []}]}
    assert bound_items(row, envelope) == (set(), set(), {key}, {key: {p}})
    row["candidates"][0]["reference_bindings"][0]["candidate_items"] = ["/2/External links/literature/0"]
    with pytest.raises(ValueError, match="numbered reference pointer"):
        bound_items(row, envelope)


@pytest.mark.parametrize("suffix,token", [("/title", "10.1234/example"), ("/doi~1url/0", "10.1234/example"),
                                         ("/doi~1url", "10.1234/different")])
def test_only_the_direct_typed_field_and_its_normalized_token_qualify(suffix, token):
    pointer, key = "/5/Reference/0", "10.1234/example"
    entry = {"role": "reference_doi", "dois": [[pointer + suffix, token, key]]}
    row = {"source_class": "unique_entry", "candidates": [
        {"reference_bindings": [{"candidate_items": [pointer]}], "doi": [key]}]}
    with pytest.raises(ValueError, match="Different typed DOI"):
        bound_items(row, {"record_index": 5, "citation_items": {pointer: entry}})
