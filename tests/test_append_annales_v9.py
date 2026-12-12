"""Synthetic controls for a source-bound one-work pilot and lossless v9 export."""

import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import append_annales_v9_20261212 as app  # noqa: E402


def sources(tmp_path, monkeypatch):
    decisions, receipts, items = {}, {}, []
    for i, pmid in enumerate([app.PILOT, "6508070"], 1):
        doi = "10.1000/control-" + str(i)
        record = "/" + str(i)
        pointer = record + "/External links/literature/0"
        decision = dict(schema="annales-work-identity/v1", pmid=pmid, doi=doi, registered_doi=doi.upper(),
                        native_pointer=pointer, record_pointer=record, source_role=app.ROLE, pubmed_sha256="a" * 64,
                        crossref_sha256="b" * 64, publisher_evidence_sha256="c" * 64)
        path = tmp_path / (pmid + ".json")
        path.write_text(json.dumps(decision))
        sha = app.digest(path.read_bytes())
        receipts[pmid] = sha, path
        decisions[pmid] = sha
        items.append(dict(pmid=pmid, record_pointer=record, item_pointer=pointer, native_role="bibliography",
                          med_status="med_without_reported_doi", pubmed_status="no_typed_doi",
                          pubmed_response_sha256="a" * 64, evidence_source="Crossref", evidence_sha256="b" * 64,
                          openalex_status="same_work_doi", openalex_candidate_doi=doi,
                          disposition="unresolved_bibliographic_discrepancy", v8_confirmed_doi=""))
    monkeypatch.setattr(app, "REVIEWED", decisions)
    work = dict.fromkeys(app.V8_WORK, "")
    work.update(doi="10.1000/old", v8_source_routes="literal")
    prior_work = app.as_tsv(app.V8_WORK, [work.values()])
    prior_items = app.as_tsv(items[0].keys(), [r.values() for r in items])
    summary = dict(distinct_doi_keys=1, literal_keys=1, native_pmid_only_items=2, attributed_pmid_only_items=0,
                   unresolved_pmid_only_items=2, external_only_keys=0, external_keys_including_literal_overlap=0)
    pins = {}
    for k, data in {"works": app.gzip_bytes(prior_work), "items": app.gzip_bytes(prior_items),
                    "summary": json.dumps(summary).encode()}.items():
        (tmp_path / k).write_bytes(data)
        pins[k] = k, app.digest(data)
    monkeypatch.setattr(app, "PRIOR", pins)
    return receipts, items, list(work), prior_work, prior_items


def test_full_restores_predecessor_and_records_source_owners(tmp_path, monkeypatch):
    receipts, items, work_header, prior_work, prior_items = sources(tmp_path, monkeypatch)
    app.project(tmp_path, tmp_path, "pilot", [receipts[app.PILOT]])
    app.project(tmp_path, tmp_path, "full", list(receipts.values()))
    work = gzip.decompress((tmp_path / "doi-lookup-v9.tsv.gz").read_bytes())
    current = gzip.decompress((tmp_path / "item-attributions-v9.tsv.gz").read_bytes())
    assert app.restore(work, work_header, {"10.1000/old"}) == prior_work
    assert app.restore(current, list(items[0])) == prior_items
    assert [r["annales_decision_sha256"] for r in app.rows_of(current)] == [sha for sha, path in receipts.values()]
    assert app.rows_of(work)[0]["m5_held"] == app.rows_of(work)[0]["m1_held"] == "NA"
    assert json.loads((tmp_path / "readback.json").read_bytes())["unresolved_pmid_only_items"] == 0


def test_wrong_saved_control_rejects_before_other_receipts(tmp_path, monkeypatch):
    receipts, *_ = sources(tmp_path, monkeypatch)
    app.project(tmp_path, tmp_path, "pilot", [receipts[app.PILOT]])
    (tmp_path / "pilot-item.tsv.gz").write_bytes(b"altered")
    receipts["6508070"][1].unlink()
    with pytest.raises(ValueError, match="persisted pilot"):
        app.project(tmp_path, tmp_path, "full", list(receipts.values()))


def test_partial_full_does_not_create_a_versioned_table(tmp_path, monkeypatch):
    receipts, *_ = sources(tmp_path, monkeypatch)
    control = [receipts[app.PILOT]]
    app.project(tmp_path, tmp_path, "pilot", control)
    with pytest.raises(ValueError, match="all reviewed decisions"):
        app.project(tmp_path, tmp_path, "full", control)
    assert not (tmp_path / "doi-lookup-v9.tsv.gz").exists()


@pytest.mark.parametrize("column,value", [("record_pointer", "/8"), ("evidence_sha256", "d" * 64),
                                         ("native_role", "reference"), ("v8_confirmed_doi", "10.1000/old")])
def test_other_position_source_and_existing_assignment_reject(tmp_path, monkeypatch, column, value):
    receipts, items, *_ = sources(tmp_path, monkeypatch)
    sha, path = receipts[app.PILOT]
    with pytest.raises(ValueError):
        app.bind_item({**items[0], column: value}, json.loads(path.read_bytes()), sha)
