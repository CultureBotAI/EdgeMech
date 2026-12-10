"""Synthetic release rows exercise the fixed Gram objects, multiplicity and review scope."""

import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import count_bacdive_gram_oppositions_20261210 as gram  # noqa: E402


def edge(subject, obj, source=gram.SOURCE, predicate=gram.PREDICATE):
    return b"\t".join([subject, predicate, obj, b"relation", source, b"other fields\n"])


def test_preserve_opposed_occurrences_and_third_status_independently():
    subject = b"kgmicrobe.strain:bacdive_1"
    pos, neg, var = gram.SIGNS
    grouped = defaultdict(lambda: defaultdict(list))
    others = Counter()
    rows = [edge(subject, obj) for obj in (pos, neg, neg, var)]
    rows += [edge(b"kgmicrobe.strain:bacdive_2", var), edge(subject, neg, source=b"other"),
             edge(subject, neg, predicate=b"other"), edge(b"kgmicrobe.strain:bacdive_01", neg)]
    assert sum(gram.record(grouped, others, row, n) for n, row in enumerate(rows, 1)) == 7
    profiles, roster = gram.summarize(grouped)
    assert profiles == {"positive+negative": {"subjects": 1, "positive_rows": 1, "negative_rows": 2,
                                              "subjects_also_variable": 1, "variable_rows_on_these_subjects": 1}}
    assert others == {"negative": 1}
    assert len(roster) == 1
    assert roster[0]["occurrences"]["negative"] == [
        {"ordinal": 2, "row_sha256": gram.sha(rows[1])}, {"ordinal": 3, "row_sha256": gram.sha(rows[2])}]


def test_pilot_rejects_a_different_raw_row():
    pos, neg, _ = gram.SIGNS
    subject = b"kgmicrobe.strain:bacdive_1"
    raw = edge(subject, pos)
    manifest = "a" * 64
    identifier = gram.occurrence_id(manifest_sha256=manifest, member="merged-kg_edges.tsv",
                                    member_sha256=gram.RELEASE_SHA, row_number=7, row_sha256=gram.sha(raw))
    lookup = {"row_sha256": gram.sha(raw), "edge_member_sha256": gram.RELEASE_SHA,
              "scope_disposition": "eligible", "ordinal": 7, "occurrence_id": identifier,
              "release_manifest_sha256": manifest}
    assert gram.expected_pilot(lookup, "test", raw)["profiles"]["positive"]["positive_rows"] == 1
    with pytest.raises(ValueError):
        gram.expected_pilot(lookup, "test", edge(subject, neg))
    with pytest.raises(ValueError):
        gram.expected_pilot({**lookup, "ordinal": 8}, "test", raw)


def test_private_read_rejects_a_mode_change_during_read(tmp_path, monkeypatch):
    path = tmp_path / "counts"
    path.write_bytes(b"counts")
    path.chmod(0o600)
    original = Path.lstat

    def changed_mode(p):
        os.chmod(p, 0o644)
        return original(p)

    monkeypatch.setattr(Path, "lstat", changed_mode)
    with pytest.raises(ValueError):
        gram.private_read(path)
