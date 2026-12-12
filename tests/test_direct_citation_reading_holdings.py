"""A paper held for two originals has independently attributed reading evidence."""

import importlib
from pathlib import Path


def test_availability_does_not_transfer_the_other_cases_reading(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    report = importlib.import_module("direct_citation_reading_holdings_20261212")
    files = {
        "aliases": '{"documented_aliases":{"10.1234/alias":"10.1234/work"}}',
        "bindings": "1\t10.1234/alias\t10.1234/work\n2\t10.1234/work\t10.1234/work\n",
        "census": ("ordinal\toccurrence_id\trow_sha256\tcensus_role\n"
                   "1\tfirst\thash1\tauthored\n2\tsecond\thash2\thistorical_only\n"),
    }
    monkeypatch.setattr(report, "pinned", lambda root, name: files[name])
    monkeypatch.setattr(report, "reader_evidence", lambda root, census: {
        ("1", "10.1234/work"): ("CONFIRMED_SELECTED_TEXT", "UNKNOWN")
    })
    monkeypatch.setattr(report, "resources", lambda root, aliases: (
        {("m1", "10.1234/work"): {"fulltext"}, ("m5", "10.1234/work"): {"abstract"}}, {}
    ))
    rows, _ = report.join_rows(None, False)
    assert [r["assessor_body"] for r in rows] == ["CONFIRMED_SELECTED_TEXT", "HISTORICAL_READING_NOT_MEASURED"]
    counts = report.summarize(rows)
    assert counts["either_body_pairs"] == 2 and counts["either_body_works"] == 1
    assert counts["m5_body_pairs"] == 0 and counts["literal_keys"] == 2
