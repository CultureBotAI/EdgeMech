"""Check article identification, transport chronology and exact metadata scope."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import replay_medra_registered_metadata_20261211 as reader


def source(doi):
    return {"DOI": doi, "type": "article-journal", "title": "Source title", "abstract": "excluded",
            "author": [{"family": "Smith", "given": "K"}], "issued": {"date-parts": [[2003]]},
            "container-title": "Sample journal", "page": "1-8"}


@pytest.mark.parametrize(("changes", "state", "positive"), [
    ({}, "article_metadata", True),
    ({"type": "dataset"}, "other_registered_type", False),
    ({"DOI": "10.9999/other"}, "different_doi", False),
    ({"DOI": "10.9999/other", "type": None}, "different_doi", False),
    ({"DOI": None}, "incomplete_registration_metadata", False),
    ({"author": "Smith"}, "article_metadata", False),
    ({"issued": {"date-parts": [[True]]}}, "article_metadata", False),
])
def test_source_identity_and_complete_positive(changes, state, positive):
    doi = "10.9999/example"
    status, fields = reader.read_csl(reader.encoded({**source(doi), **changes}), doi)
    assert status == state and "abstract" not in fields
    if state == "different_doi":
        assert "title" not in fields
    assert reader.positive_article({"state": status, "source_fields": fields}) is positive


def test_archive_reproduces_positive_before_reading_remaining(tmp_path):
    cohort = {"requests": [{"number": i, "doi": f"10.9999/{i}", "pmid": str(i + 101),
                            "url": f"{reader.ROOT}10.9999/{i}"} for i in range(2)]}
    (tmp_path / "plan.json").write_bytes(reader.encoded(cohort))
    (tmp_path / "responses").mkdir()
    for req in cohort["requests"]:
        i = req["number"]
        raw = reader.encoded(source(req["doi"])) if i == 0 else b""
        (tmp_path / f"responses/{i}.json").write_bytes(raw)
        (tmp_path / f"transfer-{i}.json").write_bytes(reader.encoded({
            "url": req["url"], "url_effective": req["url"], "method": "GET",
            "http_code": 200 if i == 0 else 404, "content_type": "application/json",
            "exitcode": 0, "num_redirects": 0, "size_download": len(raw)}))
        for k in ("started", "ended"):
            (tmp_path / f"{k}-{i}.utc").write_text(f"2026-12-11T10:20:0{i}Z")
    reader.run("pilot", tmp_path, cohort)
    reader.run("full", tmp_path, cohort)
    full = json.loads((tmp_path / "full.json").read_bytes())
    assert full["counts"] == {"article_metadata": 1, "metadata_not_supplied_in_response": 1}
    with ZipFile(tmp_path / "medra-article-metadata.zip") as archive:
        assert archive.namelist() == ["manifest.json", "responses/0.json", "responses/1.json"]
        assert archive.read("responses/0.json") == (tmp_path / "responses/0.json").read_bytes()
        receipt = json.loads(archive.read("manifest.json"))["pages"][0]
        assert receipt["planned_accept"] == reader.MIME
        assert "accept" not in receipt and receipt["response_content_type"] == "application/json"
    (tmp_path / "pilot.json").write_bytes(b"{}")
    (tmp_path / "responses/1.json").unlink()
    with pytest.raises(ValueError, match="Pilot differs"):
        reader.run("full", tmp_path, cohort)
