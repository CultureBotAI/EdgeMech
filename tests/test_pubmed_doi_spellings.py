"""Keep registry DOI, source spellings and the catalogue boundary separate."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import append_pubmed_doi_spellings_20261211 as tool  # noqa: E402


def evidence():
    pmid = "31103023"
    raw, printed, registered = tool.WORKS[pmid]
    article = {
        "uid": pmid,
        "articleids": [{"idtype": "pubmed", "value": pmid}, {"idtype": "doi", "value": raw}],
        "title": "Example.",
        "fulljournalname": "Journal",
        "volume": "23",
        "issue": "5",
        "pubdate": "2019",
        "authors": [{"name": "A I"}],
    }
    registry = {
        "DOI": registered,
        "title": ["Example"],
        "container-title": ["Journal"],
        "volume": "23",
        "issue": "5",
        "issued": {"date-parts": [[2019]]},
        "author": [{"family": "A"}],
        "resource": {"primary": {"URL": "publisher-url"}},
    }
    handles = [
        {"handle": raw, "responseCode": 100},
        {"handle": printed, "responseCode": 100},
        {
            "handle": registered,
            "responseCode": 1,
            "values": [{"type": "URL", "data": {"value": "publisher-url"}}],
        },
    ]
    return pmid, article, registry, handles


def test_matching_registered_work():
    assert tool.check_work_identity(*evidence()) == "publisher-url"


def test_printed_spelling_cannot_be_promoted_by_title_match():
    pmid, pubmed, registry, handles = evidence()
    registry["DOI"] = handles[1]["handle"]
    with pytest.raises(ValueError, match="metadata"):
        tool.check_work_identity(pmid, pubmed, registry, handles)


def test_different_registry_record_with_same_doi_rejected():
    pmid, pubmed, registry, handles = evidence()
    registry["title"] = ["Another work"]
    with pytest.raises(ValueError, match="metadata"):
        tool.check_work_identity(pmid, pubmed, registry, handles)


def test_typed_integer_for_registration():
    pmid, pubmed, registry, handles = evidence()
    handles[-1]["responseCode"] = True
    with pytest.raises(ValueError, match="Handle lookup differs"):
        tool.check_work_identity(pmid, pubmed, registry, handles)


def test_changed_primary_control_stops_before_second_work(tmp_path, monkeypatch):
    monkeypatch.setattr(tool, "load_prior", lambda root: (b"", [], set()))
    monkeypatch.setattr(tool, "read", lambda root, source: b'{"rows":[]}')
    catalog = {str(i): {"identifiers": []} for i in range(647)}
    monkeypatch.setattr(
        tool,
        "checked",
        lambda root, pin: tool.json.dumps(catalog if pin == tool.CATALOG else {}).encode(),
    )
    observed = []

    def case_row(root, pmid, *unused):
        observed.append(pmid)
        return ("control", *range(len(tool.TABLE_HEADER) - 1)), ("detail",)

    monkeypatch.setattr(tool, "case_row", case_row)
    tool.run(tmp_path, tmp_path, None)
    saved = (tmp_path / "pilot.tsv").read_bytes()
    (tmp_path / "pilot-lookup.tsv.gz").write_bytes(b"changed primary row")
    with pytest.raises(ValueError, match="digest"):
        tool.run(tmp_path, tmp_path, tool.digest(saved))
    assert observed == [tool.PILOT, tool.PILOT]
    assert not (tmp_path / "doi-lookup-v2.tsv.gz").exists()
