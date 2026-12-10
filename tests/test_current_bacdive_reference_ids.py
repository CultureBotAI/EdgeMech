"""Exercise the bounded SPARQL parser and authenticated resume, 2026-12-10."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import resolve_current_bacdive_reference_ids_20261210 as reader


def uri(token):
    return {"type": "uri", "value": token}


def row(number="28677", prop=None, value=None, typed=True):
    result = {"reference": uri(reader.BASE + number)}
    if typed:
        result["kind"] = uri(reader.KIND)
    if prop is not None:
        result.update(property=uri(prop), value={"type": "literal", "value": value})
    return result


def answer(*rows):
    return reader.encode(
        {
            "head": {"vars": ["reference", "kind", "property", "value"]},
            "results": {"bindings": rows},
        }
    )


def test_positive_and_explicit_misses():
    raw = answer(
        row(prop=reader.IDENTIFIER, value="10.1234/Example"),
        row(prop=reader.SEE, value="https://doi.org/10.1234/example"),
        row(prop=reader.SEE, value="https://pubmed.ncbi.nlm.nih.gov/3456/"),
        row("2", typed=False),
        row("3"),
        row("4", reader.IDENTIFIER, "10.1234/only", False),
    )
    found = reader.read_rows(raw, ["2", "28677", "3", "4"])
    positive = found["28677"]
    assert positive["unique_doi"] == "10.1234/example"
    assert positive["identifier_dois"] == positive["url_dois"]
    assert positive["url_pmids"] == ["3456"] and positive["identifier_pmids"] == []
    assert [found[k]["status"] for k in ("2", "3", "4")] == [
        "NO_REFERENCE",
        "NO_DOI",
        "UNCONFIRMED_TYPE",
    ]
    assert found["4"]["unique_doi"] is None
    assert positive["source_part_sha256"] == reader.sha(raw)


@pytest.mark.parametrize(
    "literal",
    [
        "1234567",
        "PMCID:PMC123",
        "abc",
        "https://doi.org.evil/10.1234/no",
        "https://doi.org@wrong.org/10.1234/no",
        "https://example.org/1234",
        "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC123/",
    ],
)
def test_untyped_or_foreign_identifier_is_retained_without_credit(literal):
    raw = answer(row(prop=reader.IDENTIFIER, value=literal))
    rec = reader.read_rows(raw, ["28677"])["28677"]
    assert rec["doi_keys"] == rec["pmid_keys"] == []
    assert rec["raw_values"][0]["value"]["value"] == literal


def test_conflicting_declared_and_url_ids():
    raw = answer(
        row(prop=reader.IDENTIFIER, value="DOI: 10.1234/Old"),
        row(prop=reader.SEE, value="https://doi.org/10.1234/new"),
    )
    rec = reader.read_rows(raw, ["28677"])["28677"]
    assert rec["unique_doi"] is None and rec["status"] == "CONFLICT"
    raw = answer(
        row(prop=reader.IDENTIFIER, value="PMID: 713"),
        row(prop=reader.IDENTIFIER, value="PMID:714"),
        row(prop=reader.IDENTIFIER, value="10.1234/one"),
    )
    rec = reader.read_rows(raw, ["28677"])["28677"]
    assert rec["identifier_pmids"] == ["713", "714"]
    assert rec["unique_doi"] is None and rec["status"] == "CONFLICT"


@pytest.mark.parametrize(
    "rows",
    [
        [row("1")],
        [row(), row()],
        [row(), row(prop=reader.SEE, value="a")],
        [row(typed=False), row(prop=reader.SEE, value="a")],
        [row(prop="https://example.org/unrequested", value="x")],
        [],
    ],
)
def test_incomplete_or_conflicting_rows_refuse(rows):
    with pytest.raises(ValueError):
        reader.read_rows(answer(*rows), ["28677"])


def test_frozen_request_cannot_change_on_reopen(tmp_path):
    ids = ["28677"]
    query = reader.query_bytes(ids)
    raw = answer(row(prop=reader.IDENTIFIER, value="10.1234/known"))
    part = tmp_path / reader.sha(query)
    part.mkdir()
    (part / "response.srj").write_bytes(raw)
    (part / "request.rq").write_bytes(query)
    receipt = {
        "ids": ids,
        "endpoint": reader.ENDPOINT,
        "request_sha256": reader.sha(query),
        "response_sha256": reader.sha(raw),
        "response_bytes": len(raw),
    }
    (part / "receipt.json").write_text(json.dumps(receipt))
    assert reader.reopen(tmp_path, query, ids)[1]["28677"]["status"] == "UNIQUE_DOI"
    (part / "request.rq").write_bytes(query + b"\n")
    with pytest.raises(ValueError):
        reader.reopen(tmp_path, query, ids)
    (part / "request.rq").write_bytes(query)
    (part / "response.srj").write_bytes(raw + b"\n")
    with pytest.raises(ValueError):
        reader.reopen(tmp_path, query, ids)


@pytest.mark.parametrize("ids", [[], ["0"], ["01"], ["4", "4"], ["1>"], ["1"] * 33])
def test_unsafe_or_unbounded_request_refuses(ids):
    with pytest.raises(ValueError):
        reader.query_bytes(ids)
