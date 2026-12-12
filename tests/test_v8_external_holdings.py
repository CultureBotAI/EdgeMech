"""Check v8 source-specific PMID selection, literal overlaps and ambiguous IDs."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_v8_external_holdings_20261211 as audit  # noqa: E402


def test_numbered_title_uses_its_own_pmid():
    row = {"doi": "10.1/example", "v8_source_routes": "literal+numbered_title",
           "external_pmid": "", "numbered_title_attributed_pmid": "42"}
    assert audit.external_work(row) == {"doi": "10.1/example", "pmid": "42",
                                        "route": "numbered_title", "literal_overlap": True}
    assert audit.external_work({"v8_source_routes": "literal"}) is None


def test_v11_uses_effective_article_identity_after_publisher_correction():
    literal = {"doi": "10.2323/jgam.60.59", "external_pmid": "25008165",
               "v10_source_routes": "literal+pmid_only_item", "v11_source_routes": "literal"}
    assert audit.external_work(literal, "v11") is None
    row = dict(doi="10.2323/jgam.60.101", v11_source_routes="publisher_doi_correction",
               v11_external_pmid="25008165", external_pmid="", external_doi_evidence="",
               numbered_title_evidence="", **dict.fromkeys(audit.SPELLING_COLUMNS, ""))
    work = audit.external_work(row, "v11")
    assert (work["doi"], work["pmid"], work["literal_overlap"]) == ("10.2323/jgam.60.101", "25008165", False)
    assert not work["source_spellings"]
    with pytest.raises(ValueError, match="Effective PMID"):
        audit.external_work(dict(row, v11_source_routes="pmid_only_item", external_pmid="123"), "v11")


def test_wrong_route_or_unclear_identifier_is_refused():
    with pytest.raises(ValueError, match="Unexpected external route"):
        audit.external_work({"v8_source_routes": "unassigned"})
    with pytest.raises(ValueError, match="Missing single external PMID"):
        audit.external_work({"v8_source_routes": "pmid_only_item", "external_pmid": "42|43"})


def test_catalog_entry_with_removed_identifier_fails_authentication():
    raw = '{"identifiers":["pmid:42"],"title":"Méthodes"}\n'.encode()
    pin = audit.sha(raw)
    entry = json.loads(raw)
    assert audit.authenticated_index({pin: entry})["pmid:42"] == {pin}
    entry["identifiers"] = []
    with pytest.raises(ValueError, match="canonical key differ"):
        audit.authenticated_index({pin: entry})


@pytest.mark.parametrize("count", [0.0, False])
def test_catalog_count_requires_an_integer(tmp_path, count):
    stamp = "2026-12-11T23:00:00Z"
    for name in ("started.utc", "finished.utc"):
        (tmp_path / name).write_text(stamp)
    (tmp_path / "catalog.json").write_text("{}")
    (tmp_path / "status.json").write_text(json.dumps({"status": "ok", "network_used": False, "catalog_records": count}))
    with pytest.raises(ValueError, match="Incomplete offline catalog snapshot"):
        audit.report("positive", None, tmp_path)


def test_v10_measures_original_and_alternate_spellings_independently(monkeypatch):
    row = dict(doi="10.1234/indexed", v10_source_routes="literal+annales_publisher_pubmed_crossref",
               annales_pmid="22", external_pmid="6", external_doi_evidence="", numbered_title_evidence="",
               med_doi_as_reported="10.1234/", pubmed_esummary_doi_as_reported="10.1234/Indexed",
               printed_doi_as_reported="10.1234/alternative")
    work = audit.external_work(row, "v10")
    assert work["literal_overlap"] and work["pmid"] == "22"
    monkeypatch.setattr(audit, "record_matches", lambda root, cat, index, selectors: sorted(selectors))
    result = audit.measure_work(work, None, {}, {})
    assert not result["doi_match"] and not result["pmid_match"]
    assert result["alternate_spelling_lookups"] == {
        "10.1234/": {"selector": None, "records": []},
        "10.1234/alternative": {"selector": "doi:10.1234/alternative", "records": ["doi:10.1234/alternative"]},
    }
