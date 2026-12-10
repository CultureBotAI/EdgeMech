"""Exercise sign, parent, category and prior-PR boundaries in the frozen range audit."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import prioritize_metatraits_capable_20261210 as audit  # noqa: E402


@pytest.fixture
def index():
    parent = "organism interacts with chemical"
    header = "ID\tlabel\tTYPE\tDOMAIN\tRANGE\tparent property\tassay outcome\tsynonym property and value TUPLES"
    rows = [header, f"{audit.PARENT}\t{parent}\towl:ObjectProperty\tmicrobe\tchemical entity\t\t\t"]
    for pred, label, sign, family in [
        ("p", "reduces", "+", "reduction"),
        ("n", "does not reduce", "-", "reduction"),
        ("g", "uses for growth", "+", "growth"),
        ("ng", "does not use for growth", "-", "growth"),
    ]:
        rows.append(
            f"{pred}\t{label}\towl:ObjectProperty\t\t\t{parent}\t{sign}\toboInOwl:hasRelatedSynonym '{family}'"
        )
    rows.append("other\tactivity\towl:ObjectProperty\t\t\tenzyme activity analyzed\t+\t")
    return audit.property_index("\n".join(rows).encode())


def group(pred, category, result, count, source=audit.SOURCES[0]):
    return {
        "native_predicate": pred,
        "source": source,
        "raw_object_category_cells": [category],
        "node_resolution": "unique",
        "range": result,
        "count": count,
    }


def test_disjoint_families_exact_category_tokens_and_source(index):
    ranges = {
        "sources": {},
        "selector": {},
        "groups": [
            group("p", audit.CHEMICAL, "fail", 4),
            group("n", "biolink:Food|" + audit.CHEMICAL, "fail", 5, audit.SOURCES[1]),
            group("n", "biolink:Food", "fail", 3),
            group("n", "unrecognized|" + audit.CHEMICAL, "unknown", 2),
            group("g", audit.CHEMICAL, "fail", 8),
            group("other", "biolink:MolecularActivity", "pass", 9),
            group("p", audit.CHEMICAL, "fail", 11, "different:source"),
        ],
    }
    pilot = audit.report(ranges, index, "p")
    assert pilot["chemical_totals"]["remaining"]["total"] == 4
    result = audit.report(ranges, index)
    remain = result["chemical_totals"]["remaining"]
    assert [remain[k] for k in audit.BUCKETS] == [4, 5, 3, 2, 0]
    assert (remain["confirmed_fail"], remain["total"]) == (12, 14)
    assert result["chemical_totals"]["addressed_in_producer_pr"]["total"] == 8
    assert result["outside_signed_chemical_parent"] == {"pass": 9, "fail": 0, "unknown": 0}
    reduction, growth = result["chemical_families"]
    assert reduction["signed_properties"]["-"]["confirmed_fail"] == 8
    assert growth["signed_properties"]["-"]["total"] == 0
    assert growth["producer_pr"] == 2173
    assert sum(row["count"] for row in result["source_predicate_category_counts"]) == 22


def test_ambiguous_node_cannot_be_definite():
    row = group("p", audit.CHEMICAL, "fail", 1)
    row["node_resolution"] = "multiple"
    with pytest.raises(ValueError, match="Unresolved node"):
        audit.outcome(row)


def test_altered_source_refused(tmp_path):
    path = tmp_path / "ranges.json"
    path.write_bytes(b"{}")
    with pytest.raises(ValueError):
        audit.authenticated_json(path, audit.RANGES)
