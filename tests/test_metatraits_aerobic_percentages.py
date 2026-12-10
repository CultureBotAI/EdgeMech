"""Synthetic conservation and release checks for the selected MetaTraits percentage count."""

import hashlib
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import count_metatraits_aerobic_percentages_20261210 as audit  # noqa: E402


def test_values_and_subject_multiplicity():
    assert [audit.percentage_class(v) for v in (b"0.0", b"100", b"0.1", b"", b"NaN", b"101", b"bad")] == [
        "zero", "hundred", "intermediate", "missing", "invalid", "invalid", "invalid"
    ]
    counts = audit.summarize({b"a": Counter(zero=2, hundred=1), b"b": Counter(missing=1), b"c": Counter(zero=1)})
    assert counts["original_occurrences"] == 5
    assert counts["subjects_with_each_class"]["zero"] == 2
    assert counts["disjoint_subject_combinations"]["zero+hundred"]["subjects_by_row_count"] == {3: 1}


def test_full_refuses_a_different_pilot_before_opening_release(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json"
    pilot.write_text('{"phase":"canary","counts":{}}')
    monkeypatch.setattr(sys, "argv", ["count", "--phase", "full", "--verified-canary", str(pilot),
                                      "--baseline", "unopened-baseline", "--edges", "unopened-release",
                                      "--output", str(tmp_path / "full.json")])
    with pytest.raises(ValueError, match="Changed evidence: pilot.json"):
        audit.main()


def test_scope_and_full_release_digest(tmp_path, monkeypatch):
    header = b"projected-test-header\n"

    def row(subject, source, value, pred=audit.PREDICATE, obj=audit.OBJECT):
        return b"\t".join([subject, pred, obj, b"relation", source, b"", b"", b"", b"", b"", value, b""]) + b"\n"

    rows = [
        row(b"other:1", audit.SOURCE, b"50"),
        row(b"NCBITaxon:1", audit.SOURCE, b"0"),
        row(b"NCBITaxon:1", audit.SOURCE, b"100.0"),
        row(b"NCBITaxon:2", audit.SOURCE, b""),
        row(b"NCBITaxon:bad", audit.SOURCE, b"25"),
        row(b"NCBITaxon:1", b"other", b"0"),
        row(b"NCBITaxon:2", audit.SOURCE, b"15", pred=b"other"),
        row(b"NCBITaxon:2", audit.SOURCE, b"99", obj=b"other"),
    ]
    content = header + b"".join(rows)
    path = tmp_path / "edges.tsv"
    path.write_bytes(content)
    whole = hashlib.sha256(content).hexdigest()
    monkeypatch.setattr(audit, "RELEASE_SHA", whole)
    monkeypatch.setattr(audit, "HEADER_SHA", hashlib.sha256(header).hexdigest())
    monkeypatch.setattr(audit, "PILOT_ROWS", {n: hashlib.sha256(rows[n - 1]).hexdigest() for n in (2, 3)})
    baseline = {"edge_member_sha256": whole, "eligible": 8, "excluded": 0,
                "by_source": {audit.SOURCE.decode(): {"eligible": 7, "excluded": 0}}}
    canary = audit.scan(path, False, baseline)
    full = audit.scan(path, True, baseline)
    assert canary["counts"] == full["pilot_subject_in_this_scope"]
    assert full["counts"]["original_occurrences"] == 3
    assert full["counts"]["distinct_subjects"] == 2
    path.write_bytes(content.replace(b"other:1", b"other:3"))
    with pytest.raises(ValueError, match="full September release"):
        audit.scan(path, True, baseline)
