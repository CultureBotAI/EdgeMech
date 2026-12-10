"""Check literal keys, compilations, coverage denominators and physical identity in the 3-family join."""

import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compare_three_family_field_holdings_20261210 as join  # noqa: E402


def row(n, keys, aliases=()):
    return n, f"urn:kg-microbe:occurrence:v1:{n:064x}", f"{n:064x}", set(keys), list(aliases)


def body():
    return {"kind": "pdf", "size_bytes": 42, "record_sha256": "a" * 64, "object_sha256": "b" * 64}


def test_private_pilot_field_doi_is_not_a_public_source_literal():
    tree = ast.parse(Path(join.__file__).read_text())
    strings = (node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
               and isinstance(node.value, str))
    assert all(join.digest(join.encoded([value])) != join.PILOT_LITERAL_KEYS_SHA256 for value in strings)


def test_distinct_occurrences_disjoint_keys_and_complementary_hosts():
    comp = join.COMPILATION
    families = {
        "shape": [row(1, [comp, "other"]), row(2, ["unheld"])],
        "gram": [row(3, [comp]), row(4, [comp, "unheld"])],
        "motility": [row(5, ["other"]), row(6, [])],
    }
    hosts = {"resources": {comp: {"m1": [body()], "m5": []},
                           "other": {"m1": [{"kind": "abstract"}], "m5": [body()]}}}
    result = join.compare(families, {comp, "other", "unheld"}, hosts)
    counts = result["combined"]
    assert (counts["originals"], counts["with_literal_field_doi"], counts["original_doi_pairs"]) == (6, 5, 7)
    assert result["literal_keys_by_exact_family_membership"] == {"shape+gram": sorted([comp, "unheld"]),
                                                                "shape+motility": ["other"]}
    assert result["inclusive_literal_key_intersections"]["shape+gram"] == 2
    assert counts["host_partitions"]["m1"]["compilation_only"] == 3
    assert counts["host_partitions"]["m5"]["other_only"] == 2
    assert counts["host_partitions"]["either"] == {
        "no_body": 2, "compilation_only": 2, "other_only": 1, "both": 1, "any_body": 4, "any_other_body": 2,
        "distinct_body_keys": 2,
    }


def test_external_identifier_never_substitutes_for_missing_literal_body():
    alias = {"literal_doi": "literal", "external_indexed_doi": "replacement"}
    cases = {"shape": [row(5, ["literal"], [alias])]}
    holdings = {"resources": {"replacement": {"m1": [body()], "m5": []}}}
    result = join.compare(cases, {"literal", "replacement"}, holdings)
    assert result["combined"]["host_partitions"]["either"]["no_body"] == 1
    assert result["source_reported_external_shape_identifications"][0]["external_indexed_doi"] == "replacement"
    assert result["source_reported_external_shape_identifications"][0]["external_key_bodies"]["m1"] == [body()]
    assert not result["located_body_records_by_literal_doi"]
    outside = join.compare(cases, {"literal"}, holdings)
    assert outside["source_reported_external_shape_identifications"][0]["external_key_bodies"] is None


@pytest.mark.parametrize("second", [row(1, []), (2, row(1, [])[1], "a" * 64, set(), [])])
def test_duplicate_ordinal_or_occurrence_rejected(second):
    with pytest.raises(ValueError, match="Duplicate"):
        join.compare({"shape": [row(1, [])], "motility": [second]}, set(), {"resources": {}})


def test_measurement_cannot_turn_an_outside_roster_doi_into_no_body():
    with pytest.raises(ValueError, match="outside measured"):
        join.compare({"gram": [row(1, ["absent"])]}, {"another"}, {"resources": {}})


def test_uses_previous_positive_body_validation():
    with pytest.raises(ValueError, match="positive byte size"):
        join.compare({"motility": [row(1, ["doi"])]}, {"doi"},
                     {"resources": {"doi": {"m1": [{"kind": "fulltext"}], "m5": []}}})


@pytest.mark.parametrize("family,ordinal_key", [("shape", "row_number"), ("gram", "ordinal"), ("motility", "ordinal")])
def test_select_only_retained_own_field_keys(family, ordinal_key, monkeypatch):
    monkeypatch.setitem(join.COUNTS, family, 1)
    raw = {ordinal_key: 1, "row_sha256": "b" * 64, "occurrence_id": row(1, [])[1],
           "links": [{"status": "med_exact", "literal_doi": "shape-key"}], "direct_doi_keys": ["own-key"],
           "record_doi_mentions": ["context-only"], "opposite_fields": ["opposite"]}
    family_report = {"occurrences" if family == "gram" else "rows": [raw]}
    [item] = join.cases(family, family_report, 1)
    assert item[3] == ({"shape-key"} if family == "shape" else {"own-key"})

