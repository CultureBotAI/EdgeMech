"""Regressions for the prospective BacDive field/record matching certificate."""

import csv
import importlib
import itertools
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("match_field_witnesses_to_records_20261213")


def test_matching_agrees_with_brute_force(audit):
    works, records = ("A", "B", "C"), (1, 2, 3)
    edges = list(itertools.product(works, records))
    for mask in range(1 << len(edges)):
        graph = {w: {} for w in works}
        for bit, (w, r) in enumerate(edges):
            if mask & (1 << bit):
                graph[w][r] = bit
        matches, left_cover, right_cover = audit.matching(graph)
        choices = itertools.product(*[(None, *graph[w]) for w in works])
        optimum = max(len(set(c) - {None}) for c in choices)
        assert len(matches) == len(set(matches.values())) == optimum
        assert all(r in graph[w] for w, r in matches.items())
        assert len(left_cover) + len(right_cover) == optimum
        assert all(w in left_cover or r in right_cover for w in works for r in graph[w])


def make_tsv(path, header, data):
    with path.open("w", newline="") as output:
        table = csv.writer(output, delimiter="\t", lineterminator="\n")
        table.writerow(header.split())
        table.writerows(data)
    return path


def test_source_only_baseline_and_unresolved_native_position(audit, tmp_path):
    record_rows = make_tsv(
        tmp_path / "records.tsv",
        "raw_index bacdive_id route representative_ordinal occurrence_id row_sha256 "
        "planned_field_ordinals literal pmid_with_doi pmid_unresolved title_item",
        [[0, 16, "planned_field_record", 19, "u19", "h19", "19", 1, 0, 1, 0]],
    )
    pending, recorded, rows, counts = audit.read_records(record_rows, {}, {19: ("u19", "h19")})
    assert pending == {16: (19, "u19", "h19")} and recorded == {19: 16}
    positions = make_tsv(
        tmp_path / "positions.tsv",
        "raw_index bacdive_id record_route representative_ordinal series doi source_role pointer",
        [
            [
                0,
                16,
                "planned_field_record",
                19,
                "literal",
                "doi-A",
                "reference_doi",
                "/0/Reference/2",
            ],
            [0, 16, "planned_field_record", 19, "pmid_item", "", "bibliography", "/0/External/0"],
        ],
    )
    numbered, n, works = audit.checked_source_positions(positions, rows, counts)
    assert numbered == {("/0/Reference/2", "doi-A"): 16} and (n, works) == (2, 1)
    with pytest.raises(ValueError, match="counts differ"):
        audit.checked_source_positions(positions, rows, {})
    with pytest.raises(ValueError, match="Unknown or repeated"):
        audit.read_records(record_rows, {}, {})


def test_ranked_candidate_requires_numbered_match_and_qualifying_identity(audit, tmp_path):
    path = make_tsv(
        tmp_path / "ranked.tsv",
        "doi ordinal occurrence_id row_sha256 numbered",
        [["doi-A", 7, "urn7", "hash7", '[["/0/Reference/2","105"]]']],
    )
    strict, ids, refs = {"doi-A": {7}}, {7: ("urn7", "hash7")}, {("/0/Reference/2", "doi-A"): 26}
    assert audit.ranked_records(path, strict, ids, refs) == {7: 26}
    with pytest.raises(KeyError):
        audit.ranked_records(path, strict, ids, {("/0/Reference/2", "doi-B"): 26})
    with pytest.raises(ValueError, match="qualifying physical field"):
        audit.ranked_records(path, {"doi-A": {8}}, ids, refs)
