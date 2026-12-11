"""Regression controls for direct-field, same-record and protected one-original scope."""
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_direct_field_population_20261211 as reader  # noqa: E402


def test_reference_item_multiplicity_and_doi_multiplicity_are_separate():
    row = dict(direct_dois=["d"], field_to_reference_item_and_doi=[("f1", "p", "d"), ("f2", "q", "d")],
               field_pointers=["f1", "f2"], record_doi_roles=["bibliography_doi"], record_identity="unique_record")
    summary = reader.summarize([row])
    assert summary["doi_bearing_item_count_multiple"] == summary["literal_doi_count_one"] == 1
    assert summary["field_doi"] == summary["checked"] == 1


@pytest.mark.parametrize("roles,category", [
    (["record_doi", "bibliography_doi"], "bibliography_only_ignoring_version"),
    (["bibliography_doi", "reference_doi"], "bibliography_and_record_reference"),
    (["record_doi", "text_candidate"], "no_bibliography_or_reference_doi"),
])
def test_bibliography_distinct_from_direct_source(roles, category):
    r = dict(direct_dois=[], field_to_reference_item_and_doi=[("f", "p", None)], field_pointers=["f"],
             record_identity="unique_record", record_doi_roles=roles)
    summary = reader.summarize([r])
    assert summary["without_field_doi_" + category] == summary["resolved_item_count_one"] == 1
    assert summary["distinct_direct_dois"] == 0


def test_unresolved_binding_cannot_supply_either_candidate():
    fields = [("f", [{"unique": False, "items": [{"p": "p1"}, {"p": "p2"}]},
                     {"unique": True, "items": [{"p": "other"}]}])]
    result = reader.direct_items(fields, lambda b: b["items"][0], lambda b: b["unique"],
                                 lambda i: i["p"], lambda i: [])
    assert result == [("f", "other", None)]


def test_invalid_pilot_precedes_all_expansion(tmp_path):
    pilot = tmp_path / "pilot.json.gz"
    pilot.write_bytes(b"invalid")
    pilot.chmod(0o600)
    with pytest.raises(ValueError, match="before population input access"):
        reader.run(tmp_path / "missing", tmp_path / "missing-edge", tmp_path, True)


@pytest.mark.parametrize("positions, expected", [([2], "unique_token"), ([2, 5], "ambiguous_tokens")])
def test_historical_deposit_tokens_retain_candidate_and_qualified_paths(positions, expected):
    row = dict(ordinal=9, occurrence_id="oid", row_sha256="hash", bacdive_id=7,
               target="strain", disposition="no_matching_token")
    item = dict(item="/2/Reference/1", typed_doi=[])
    overlay = dict(row, matches=[dict(field="/2/field", comma_token_index=p) for p in positions],
                   qualified_own_keys=[],
                   field_references=dict(status="unique_reference_items", locator="/2/@ref",
                                         items=[dict(candidates=[item])]))
    (fields, qualified, keys, status), context = reader.encoded_deposit(row, overlay)
    assert fields == ["/2/field"] and keys == [] and status == "historical_encoding_" + expected
    assert context["candidate_field_to_reference_item_and_doi"] == [("/2/field", "/2/Reference/1", None)]
    assert bool(qualified) == (len(positions) == 1)
    assert context["prior_disposition"] == "no_matching_token"
    overlay["ordinal"] = 10
    with pytest.raises(ValueError, match="different row"):
        reader.encoded_deposit(row, overlay)


def test_catalogue_queries_use_verified_bytes_after_path_changed(tmp_path, monkeypatch):
    path = tmp_path / "doi-full.sqlite"
    with sqlite3.connect(path) as source:
        source.executescript("CREATE TABLE records(record_index INTEGER, bacdive_id INTEGER);"
                             "INSERT INTO records VALUES (2,7);"
                             "CREATE TABLE doi_occurrences(record_index INTEGER, role TEXT);"
                             "INSERT INTO doi_occurrences VALUES(2, 'bibliography_doi')")
    original = path.read_bytes()
    monkeypatch.setattr(reader, "CATALOG", reader.digest(original))

    def swap_after_verification(p, expected):
        assert p == path and reader.digest(original) == expected
        path.write_bytes(b"replacement")
        return original

    monkeypatch.setattr(reader, "checked_file", swap_after_verification)
    with sqlite3.connect(":memory:") as db:
        reader.load_catalogue(tmp_path, db)
        assert reader.record_roles(db)(7) == ("unique_record", ["bibliography_doi"])
