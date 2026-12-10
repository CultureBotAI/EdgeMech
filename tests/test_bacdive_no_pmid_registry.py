"""Check DOI identity, registry result cardinality and API failure accounting."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def registry(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_no_pmid_registry_20261209")


def crossref(items):
    return {
        "status": "ok",
        "message-type": "work-list",
        "message": {"items": items, "total-results": len(items)},
    }


def test_exact_registry_identity_and_cardinality(registry):
    row = {"DOI": "10.1000/AB", "type": "book", "title": ["Volume"]}
    assert registry.parse("10.1000/ab", "Crossref", crossref([row]))["type"] == "book"
    assert registry.parse("10.1000/ab", "Crossref", crossref([])) is None
    with pytest.raises(ValueError, match="identity"):
        registry.parse("10.1000/other", "Crossref", crossref([row]))
    with pytest.raises(ValueError, match="ambiguous"):
        registry.parse("10.1000/ab", "Crossref", crossref([row, row]))


def test_datacite_requires_both_ids(registry):
    attrs = {"doi": "10.1000/b", "types": {"resourceTypeGeneral": "Dataset"}, "titles": []}
    incoming = {"data": {"id": "10.1000/a", "attributes": attrs}}
    with pytest.raises(ValueError, match="attributes DOI"):
        registry.parse("10.1000/a", "DataCite", incoming)
    with pytest.raises(ValueError, match="identity"):
        registry.parse("10.1000/b", "DataCite", incoming)


@pytest.mark.parametrize("count", [False, True, 0.0, 1.0])
def test_noninteger_registry_count_never_establishes_identity_or_absence(registry, count):
    items = [{"DOI": "10.1000/ab", "type": "book", "title": []}] if count else []
    response = crossref(items)
    response["message"]["total-results"] = count
    with pytest.raises(ValueError, match="invalid Crossref result"):
        registry.parse("10.1000/ab", "Crossref", response)


def test_empty_mapping_is_not_an_empty_result_array(registry):
    response = crossref([])
    response["message"]["items"] = {}
    with pytest.raises(ValueError, match="invalid Crossref result"):
        registry.parse("10.1000/ab", "Crossref", response)


@pytest.mark.parametrize(
    "states,wanted", [([429], "registry_error"), ([404, 404], "missing_at_both_registries")]
)
def test_unavailable_does_not_assign_a_type(monkeypatch, tmp_path, registry, states, wanted):
    statuses = iter(states)

    def respond(doi, provider, cache, offline):
        return {"url": registry.request_url(doi, provider), "status": next(statuses), "body": None}

    monkeypatch.setattr(registry, "response_for", respond)
    result = registry.resolve("10.1000/b", {}, tmp_path, True)
    assert result["state"] == wanted and "metadata" not in result
    assert len(result["checked"]) == len(states)


def test_cached_request_identity_checked(monkeypatch, tmp_path, registry):
    monkeypatch.setattr(registry, "response_for", lambda *args: {"url": "https://example.invalid/"})
    with pytest.raises(ValueError, match="cache request mismatch"):
        registry.resolve("10.1000/b", {}, tmp_path, True)
