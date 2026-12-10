"""Regression controls for the dated current DSMZ DOI registry/MED bibliography comparison."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import check_current_bacdive_reference_bibliography_20261210 as reader  # noqa: E402


def test_same_exact_literals_are_requested_from_each_provider():
    keys = ["10.1234/one", "10.1234/two"]
    registry = parse_qs(urlsplit(reader.url_for("crossref", keys)).query)
    med = parse_qs(urlsplit(reader.url_for("epmc_med", keys)).query)
    assert registry["filter"] == ["doi:10.1234/one,doi:10.1234/two"]
    assert med["query"] == ['SRC:MED AND (DOI:"10.1234/one" OR DOI:"10.1234/two")']
    assert set(med) == {"query", "resultType", "pageSize", "format"}
    assert registry["select"] == ["DOI,type,title"]


@pytest.mark.parametrize("provider", ["crossref", "epmc_med"])
def test_zero_hit_requires_complete_array_and_integer_count(provider):
    def parse(entries, count):
        value = (
            {
                "message-type": "work-list",
                "status": "ok",
                "message": {"items": entries, "total-results": count},
            }
            if provider == "crossref"
            else {"resultList": {"result": entries}, "hitCount": count}
        )
        return reader.parse(provider, json.dumps(value), ["10.1234/x"])

    assert not parse([], 0)
    for entries, count in (({}, 0), ([], False), ([], 1)):
        with pytest.raises(ValueError, match="provider results"):
            parse(entries, count)


def test_med_identity_and_multiplicity_preserved():
    row = {"source": "MED", "pmid": "123", "id": "123", "doi": "10.1234/X", "title": "Title."}

    def parse(rows):
        return reader.parse(
            "epmc_med",
            json.dumps({"hitCount": len(rows), "resultList": {"result": rows}}),
            ["10.1234/x"],
        )

    result = parse([row, row | {"id": "124", "pmid": "124"}])["10.1234/x"]
    assert reader.classify([], result) == "MULTIPLE_IDENTITIES"
    for changed in ({"doi": "10.1234/y"}, {"source": "PMC"}, {"id": "124"}):
        with pytest.raises(ValueError):
            parse([row | changed])


def test_title_strings_and_missing_provider_roles_are_distinct():
    c = [{"title": "A <i>white</i> stone"}]
    assert reader.classify(c, [{"title": "A white stone."}]) == "REGISTERED_MED_TITLE_AGREES"
    assert reader.classify(c, [{"title": "A blue stone."}]) == "REGISTERED_MED_TITLES_DIFFER"
    assert reader.classify(c, []) == "REGISTERED_NO_MED_RESULT"
    assert reader.classify([], []) == "NEITHER_EXACT_LOOKUP_RETURNED"


def test_altered_pilot_is_refused_before_any_full_source_access(tmp_path):
    wrong = tmp_path / "wrong.json"
    wrong.write_text("{}")
    with pytest.raises(ValueError, match="enrolled digest"):
        reader.audit(SimpleNamespace(verified_pilot=wrong))
