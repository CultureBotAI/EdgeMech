"""Regression checks for the raw-summary concordance counts."""

import hashlib
import json
import runpy
from decimal import Decimal
from pathlib import Path

import pytest

HELPER = Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_native_acid_summaries.py"
api = runpy.run_path(str(HELPER))
compare, native_result = api["compare"], api["native_result"]


def item(label="A", positive=10):
    return {"name": "builds acid from: " + label, "is_discrete": True,
            "majority_label": f"false: ({100 - positive:.0f}%)", "num_observations": 10,
            "unique_databases": 1, "percentages": {"true": positive, "false": 100 - positive}}


def inputs(tmp_path, entries, nodes, summaries):
    edges = ["\t".join([s, "METPO:2000028", o, "RO:0002234", "infores:metatraits",
                        "observation", "automated_agent", str(p), "", "", "", "", ""])
             for s, o, p in entries]
    manifest = {"control": {"subject": "s", "object": "a", "positive_percent": 10,
                            "native_line": 1, "summary_index": 0, "observations": 10, "databases": 1}}
    for key, data in (("projection", "\n".join(edges)),
                      ("nodes", "id\tname\n" + "\n".join(f"{k}\t{v}" for k, v in nodes)),
                      ("native", "\n".join(map(json.dumps, summaries)))):
        path = tmp_path / key
        path.write_bytes((data + "\n").encode())
        manifest[key] = {"path": key, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    return path


def test_unique_source_candidates_and_duplicate_release_multiplicity(tmp_path):
    records = [{"tax_name": "Taxon", "summaries": [item(), item("B", 0), item("C"), item("C")]}]
    entries = [("s", "a", 10), ("s", "b", 0), ("s", "b", 0), ("s", "c", 0),
               ("s", "d", 0), ("t", "a", 0), ("s", "no-node", 0)]
    nodes = [("s", "Taxon"), ("a", "A"), ("b", "B"), ("c", "C"), ("d", "D"), ("t", "Other")]
    path = inputs(tmp_path, entries, nodes, records)
    pilot = compare(path, True)
    assert pilot["physical_rows"] == 1
    result = compare(path, False)
    assert result["physical_rows"] == 7
    assert result["by_released_positive_percentage"] == {
        "nonzero": {"exact_negative_and_percentage": 1},
        "zero": {"exact_negative_and_percentage": 2, "multiple_native_items_for_labels": 1,
                 "no_exact_native_trait_label_for_taxon": 1, "no_exact_native_taxon_label": 1,
                 "missing_endpoint_label": 1},
    }


def test_colliding_endpoint_labels_and_pin_verification(tmp_path):
    path = inputs(tmp_path, [("s", "a", 10), ("s", "alias", 10)],
                  [("s", "Taxon"), ("a", "A"), ("alias", "A")],
                  [{"tax_name": "Taxon", "summaries": [item()]}])
    assert compare(path, False)["by_released_positive_percentage"]["nonzero"] == {
        "multiple_released_endpoint_pairs_for_labels": 2}
    assert compare(path, True)["by_released_positive_percentage"]["nonzero"] == {
        "multiple_released_endpoint_pairs_for_labels": 1}
    with (tmp_path / "native").open("a") as stream:
        stream.write('{"tax_name": "Another", "summaries": []}\n')
    with pytest.raises(ValueError, match="digest"):
        compare(path, True)


def test_selected_negative_sign_and_numeric_share_are_independent():
    source = item(positive=Decimal("0.09"))
    source["majority_label"] = "false: (100%)"
    assert native_result(source, Decimal("0.09")) == "exact_negative_and_percentage"
    assert native_result(source, Decimal("0")) == "positive_percentage_differs"
    source["majority_label"] = "No robust majority"
    assert native_result(source, Decimal("0.09")) == "nonnegative_or_indeterminate_majority"
    source["majority_label"] = "false: (20%)"
    assert native_result(source, Decimal("0.09")) == "majority_label_percentage_differs"
    source["percentages"] = {"false": Decimal("99.99")}
    assert native_result(source, Decimal(0)) == "missing_positive_percentage"


@pytest.mark.parametrize("malformed", [False, "0", None])
def test_non_numeric_native_percentages_are_unresolved(malformed):
    source = item(positive=0)
    source["percentages"]["true"] = malformed
    assert native_result(source, Decimal(0)) == "invalid_percentage"


def test_numeric_fractional_pilot_uses_persisted_decimal(tmp_path):
    source = item(positive=16.67)
    source["num_observations"] = 6
    path = inputs(tmp_path, [("s", "a", "16.67")], [("s", "Taxon"), ("a", "A")],
                  [{"tax_name": "Taxon", "summaries": [source]}])
    manifest = json.loads(path.read_bytes())
    manifest["control"].update(positive_percent=16.67, observations=6)
    path.write_text(json.dumps(manifest))
    assert compare(path, True)["by_released_positive_percentage"]["nonzero"] == {
        "exact_negative_and_percentage": 1}
