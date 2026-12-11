"""Regression controls for direct-field, same-record and protected one-original scope."""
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
