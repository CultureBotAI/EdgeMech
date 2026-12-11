"""Exercise private record and position ownership using synthetic catalogue excerpts."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from project_continuous_metatraits_summary_20261211 import compiled_item  # noqa: E402

ITEM = {"name": "Example", "is_discrete": False, "majority_label": "Median: 10 %",
        "num_observations": 5, "unique_databases": 2, "percentages": {}}


def record(name, items):
    return (json.dumps({"tax_name": name, "summaries": items}) + "\n").encode()


def test_exact_species_and_summary_position():
    earlier = record("Target other", [ITEM])
    target = record("Target", [{**ITEM, "name": "Other"}, ITEM])
    result = compiled_item(gzip.compress(earlier + target), "Target", "Example")
    assert result["physical_jsonl_line"] == 2 and result["summary_pointer"] == "/summaries/1"
    assert result["raw_line_sha256"] == hashlib.sha256(target).hexdigest()
    assert result["source_item"] == ITEM


@pytest.mark.parametrize("lines", [
    [record("Target other", [ITEM])],
    [record("Target", [ITEM]), record("Target", [ITEM])],
    [record("Target", [ITEM, ITEM])],
    [record("Target", [{**ITEM, "percentages": {"true": 10}}])],
    [record("Target", [{**ITEM, "unique_databases": True}])],
])
def test_rejects_ambiguous_or_incompatible_source(lines):
    with pytest.raises(ValueError):
        compiled_item(gzip.compress(b"".join(lines)), "Target", "Example")
