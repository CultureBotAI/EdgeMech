"""Paper-reuse grouping preserves every raw source pointer and release identity."""
import hashlib
import io
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_bacdive_shape_paper_reuse_20261209 as independent
import count_bacdive_shape_paper_reuse_20261209 as writer
from count_bacdive_shape_paper_reuse_20261209 import LINKED, project, run


def sample_row(ordinal):
    token = {"role": "reference_doi", "raw_token": "10.1111/A", "normalized_doi": "10.1111/a",
             "pointer": "/1/Reference/0/doi", "start_char": 4, "end_char": 13}
    entry = {"raw_reference_id": "07", "reference_id": "7", "reference_pointer": "/1/Reference/0",
             "doi_occurrences": [token]}
    link = {"resolution": "unique", "raw_reference_id": 7, "reference_id": "7",
            "ref_pointer": "/1/cell/@ref/0", "entries": [entry]}
    return {
        "row_number": ordinal, "occurrence_id": f"occurrence-{ordinal}", "row_sha256": "row-digest",
        "bacdive_id": 50, "raw_record_indices": [1], "producer_projection_sha256": "producer",
        "producer_rows": [{"row_number": 8, "sha256": "row-sha"}], "disposition": LINKED,
        "matching_field_observations": [{"field_pointer": "/1/cell/shape", "owner_pointer": "/1/cell",
                                         "reference_links": [link], "external_malformed_leads": ["unused"]}],
    }


def render(rows, ordinal=None):
    output = io.BytesIO()
    summary = project(map(json.dumps, rows), ordinal, output)
    return summary, [json.loads(line) for line in output.getvalue().splitlines()]


def test_shared_paper_multiple_papers_and_distinct_duplicate_paths():
    first, second = sample_row(31), sample_row(32)
    links = first["matching_field_observations"][0]["reference_links"]
    same = deepcopy(links[0])
    same["ref_pointer"] = "/1/cell/@ref/1"
    same["raw_reference_id"] = "007"
    links.append(same)
    entry = links[0]["entries"][0]
    other = dict(entry["doi_occurrences"][0], normalized_doi="10.2222/b", raw_token="10.2222/B",
                 pointer="/1/Reference/0/bibliography", role="bibliography_doi")
    entry["doi_occurrences"] += [other, dict(other, role="data_record_doi"),
                                 dict(other, role="untyped_doi")]
    links.append(dict(same, resolution="ambiguous", entries=[entry, entry]))
    summary, pairs = render([first, second])
    assert summary["occurrences_per_doi_histogram"] == {1: 1, 2: 1}
    assert summary["selected_occurrences_with_multiple_dois"] == 1
    assert summary["repeat_pair_fraction_after_first_per_doi"] == {"numerator": 1, "denominator": 3}
    assert summary["owner_reference_token_paths"] == 4
    assert summary["scientific_review_credit"] == 0
    assert [(p["row_number"], p["normalized_doi"]) for p in pairs] == [
        (31, "10.1111/a"), (31, "10.2222/b"), (32, "10.1111/a"),
    ]
    paths = pairs[0]["source_paths"]
    assert [p["ref_pointer"] for p in paths] == ["/1/cell/@ref/0", "/1/cell/@ref/1"]
    assert [p["field_raw_reference_id"] for p in paths] == [7, "007"]
    assert [p["entry_raw_reference_id"] for p in paths] == ["07", "07"]
    assert [p["start_char"] for p in paths] == [4, 4]
    assert [(p["occurrence_id"], p["row_sha256"]) for p in pairs] == [
        ("occurrence-31", "row-digest"), ("occurrence-31", "row-digest"), ("occurrence-32", "row-digest"),
    ]


def test_zero_denominator_and_exact_selector():
    row = sample_row(32)
    row["disposition"] = "shape_field_without_unique_literal_bibliographic_doi"
    summary, pairs = render([sample_row(31), row], ordinal=32)
    assert not pairs and summary["selected_occurrences"] == 1
    assert summary["repeat_pair_fraction_after_first_per_doi"] == {"numerator": 0, "denominator": 0}
    with pytest.raises(ValueError, match="absent"):
        render([row], ordinal=33)
    with pytest.raises(ValueError, match="one-to-one"):
        render([row, dict(row, row_number=33)])


def test_altered_input_is_rejected_without_partial_files(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.write_text(json.dumps(sample_row(1)) + "\n")
    with pytest.raises(ValueError, match="frozen"):
        run(source, target)
    assert not target.exists()


def test_sql_verifier_rejects_rebound_owner_even_with_updated_pair_digest(tmp_path, monkeypatch):
    original = tmp_path / "source"
    original.write_text(json.dumps(sample_row(23), sort_keys=True) + "\n")
    pin = hashlib.sha256(original.read_bytes()).hexdigest()
    query = Path(independent.__file__).with_suffix(".sql").read_text()
    (tmp_path / "verification.sql").write_text(query.replace(writer.OCCURRENCES_SHA256, pin))
    monkeypatch.setattr(independent, "__file__", str(tmp_path / "verification.py"))
    monkeypatch.setitem(independent.PINNED_SUMMARY_INPUTS, "input_occurrences_sha256", pin)
    monkeypatch.setattr(writer, "OCCURRENCES_SHA256", pin)
    output = tmp_path / "out"
    run(original, output)
    assert independent.check(original, output, None)["source_paths"] == 1
    pair_file, summary_file = output / "pairs.jsonl", output / "summary.json"
    pair = json.loads(pair_file.read_text())
    pair["source_paths"][0]["field_raw_reference_id"] = "7"
    pair_file.write_text(json.dumps(pair, sort_keys=True) + "\n")
    summary = json.loads(summary_file.read_text())
    summary["pair_stream_sha256"] = hashlib.sha256(pair_file.read_bytes()).hexdigest()
    summary_file.write_text(json.dumps(summary))
    with pytest.raises(independent.duckdb.InvalidInputException, match="multiset differs"):
        independent.check(original, output, None)


@pytest.mark.parametrize("replaced_key", sorted(independent.PINNED_SUMMARY_INPUTS))
def test_readback_rejects_each_substituted_snapshot_identity(tmp_path, replaced_key):
    summary = dict(independent.PINNED_SUMMARY_INPUTS)
    summary[replaced_key] = "0" * 64
    (tmp_path / "summary.json").write_text(json.dumps(summary))
    with pytest.raises(ValueError, match=replaced_key):
        independent.check(tmp_path / "unused", tmp_path, None)
