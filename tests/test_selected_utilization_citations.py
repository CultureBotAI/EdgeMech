"""Synthetic controls for a frozen utilization citation trace (EdgeMech #659, 2026-12-10)."""

import copy
import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_selected_utilization_citations_20261210 as trace  # noqa: E402

DOI = "10.1000/example"
CHEMICAL = "CHEBI:1"
HEADER = "\t".join(trace.PRODUCER_COLUMNS) + "\n"


def edge(publications="DOI:10.1000/Example|https://example.org", obj=CHEMICAL, source="infores:bacdive"):
    result = dict.fromkeys(trace.PRODUCER_COLUMNS, "")
    result.update(subject="kgmicrobe.strain:bacdive_1", predicate="TEST:1", object=obj, relation="TEST:2",
                  primary_knowledge_source=source, knowledge_level="observation",
                  agent_type="manual_agent", publications=publications)
    return result


def test_release_verifies_all_bytes_and_preserves_eligible_and_excluded_duplicates(tmp_path, monkeypatch):
    source = [edge(), edge(), edge(obj="CHEBI:10"), edge(publications="doi:" + DOI + "-other"),
              edge(source="other"), edge(publications="url:https://doi.org/" + DOI)]
    raw = HEADER.encode() + b"".join(("\t".join(trace.key(row)) + "\n").encode() for row in source)
    path = tmp_path / "edges.tsv"
    path.write_bytes(raw)
    pin = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(trace, "RELEASE_SHA", pin)
    manifest = {"edge_member_sha256": pin, "release_manifest_sha256": "a" * 64}
    args = (path, [True, False, True, True, True, True], 1, 6, manifest, DOI, CHEMICAL)
    rows = trace.selected_originals(*args, None)
    assert [(r["ordinal"], r["eligible"]) for r in rows] == [(1, True), (2, False)]
    assert rows[0]["row_sha256"] == rows[1]["row_sha256"]
    assert rows[0]["occurrence_id"] != rows[1]["occurrence_id"]
    assert trace.selected_originals(*args, 1) == rows[:1]
    path.write_bytes(raw[:-1] + b" ")
    with pytest.raises(ValueError, match="Physical September"):
        trace.selected_originals(*args, 1)


@pytest.mark.parametrize("field", trace.PRODUCER_COLUMNS)
def test_every_producer_column_contributes_to_match(field):
    original = edge()
    assert trace.key(original) != trace.key({**original, field: "different"})


def evidence(ordinal):
    return {"ordinal": ordinal, "eligible": True, "edge": edge(), "producer_rows": [{"physical_line": 3}],
            "record_resolution": "unique", "raw_records": [{"fields": [{
                "matched_doi_items": ["/1/Reference/1"], "candidate_reference_items": [["/1/Reference/1"]],
                "ambiguous_or_missing_reference": False}]}]}


def test_missing_or_ambiguous_raw_records_and_producer_multiplicity_are_preserved():
    rows = [evidence(i) for i in (1, 2, 3)]
    rows[1].update(record_resolution="ambiguous", producer_rows=[{}, {}])
    rows[2]["raw_records"][0]["fields"][0]["matched_doi_items"] = []
    summary = trace.report(rows, DOI, CHEMICAL, "full")
    assert (summary["unique_producer_matches"], summary["unique_record_and_field_doi_matches"]) == (2, 1)
    assert summary["rows"] == rows


@pytest.mark.parametrize("second_owner", [[], ["/1/Reference/8"], ["/1/Reference/1"], ["/1/Reference/8", "/1/Reference/9"]])
def test_additional_raw_ref_retains_any_match_only(second_owner):
    row = evidence(1)
    field, = row["raw_records"][0]["fields"]
    field["candidate_reference_items"].append(second_owner)
    field["ambiguous_or_missing_reference"] = len(second_owner) != 1
    assert trace.field_counts([row]) == {"unique_record_with_any_field_doi_match": 1,
                                         "unique_record_and_field_doi_matches": 0}


def test_two_separate_doi_bearing_fields_count_once_as_any_and_never_as_unique():
    row = evidence(1)
    fields = row["raw_records"][0]["fields"]
    fields.append(copy.deepcopy(fields[0]))
    assert trace.field_counts([row]) == {"unique_record_with_any_field_doi_match": 1,
                                         "unique_record_and_field_doi_matches": 0}


def test_reconstructs_whole_canary_independently_of_supplied_pin(tmp_path, monkeypatch):
    rows = [evidence(i) for i in (1, 2)]
    monkeypatch.setattr(trace, "eligibility", lambda *_: ([True, True], 1, 2, {}))
    monkeypatch.setattr(trace, "selected_originals", lambda *a: copy.deepcopy(rows if a[-1] is None else rows[:1]))
    monkeypatch.setattr(trace, "enrich", lambda *_: None)
    args = SimpleNamespace(chemical=CHEMICAL, doi=DOI, ordinal=1, canary=None, canary_sha256=None,
                           edges=None, scope=None, out=tmp_path / "pilot")
    trace.run(args)
    authentic = args.out.read_bytes()
    args.canary, args.out, args.canary_sha256 = args.out, tmp_path / "full", trace.sha(authentic)
    trace.run(args)
    assert trace.private_read(args.out)
    forged = authentic.replace(b'"new_assessments":0', b'"new_assessments":1')
    assert forged != authentic
    args.canary.write_bytes(forged)
    args.canary_sha256 = trace.sha(forged)
    args.out = tmp_path / "forged-full"
    with pytest.raises(ValueError, match="reconstructed canary"):
        trace.run(args)
    assert not args.out.exists()
