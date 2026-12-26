import importlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def producer(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts/adhoc"))
    return importlib.import_module("prepare_bacdive_citation_20261208")


def accession_case():
    return {"subject": "kgmicrobe.strain:bacdive_9045", "subject_label": "BacDive 9045",
            "predicate": "biolink:close_match", "object": "kgmicrobe.strain:DSM-51449",
            "object_label": "DSM 51449"}


def raw(number, collection):
    return {"General": {"BacDive-ID": number, "doi": "example", "NCBI tax id":
                        {"NCBI tax id": 123, "Matching level": "species"}},
            "External links": {"culture collection no.": collection, "@ref": 12},
            "Reference": [{"@id": 12, "catalogue": "Synthetic reference"}]}


def test_single_conflicting_accession_preserves_raw_value_and_queue(producer, tmp_path):
    case = accession_case()
    records = producer.index_records([case], [raw(9045, "DSM 51448")])
    result = producer.make_sidecar(case, records)
    assert result["disposition"] == "conflicting_field" and result["review_status"] == "queued"
    assert result["production_credit"] == 0
    assert result["occurrence"]["object_label"] == "DSM 51449"
    assert [(f["pointer"], f["value"]) for f in result["fields"]] == [
        ("/0/External links/culture collection no.", "DSM 51448")
    ]
    assert result["fields"][0]["refs"][0]["pointer"] == "/0/Reference/0"
    out = tmp_path / "synthetic.json"
    data = producer.encoded(result)
    producer.save_once(out, data)
    producer.save_once(out, data)
    with pytest.raises(ValueError, match="Existing output differs"):
        producer.save_once(out, b"{}")
    assert json.loads(out.read_bytes()) == result


@pytest.mark.parametrize("mode", [0o640, 0o644])
def test_replay_refuses_publicly_readable_receipt(producer, tmp_path, mode):
    out = tmp_path / "receipt.json"
    producer.save_once(out, b"{}")
    out.chmod(mode)
    with pytest.raises(ValueError, match="private"):
        producer.save_once(out, b"{}")
    assert out.read_bytes() == b"{}"


@pytest.mark.parametrize("literal", ["CIP 8542", "DSM 51448, CIP 8542", ""])
def test_other_accessions_are_insufficient_to_declare_conflict(producer, literal):
    case = accession_case()
    result = producer.make_sidecar(case, producer.index_records([case], [raw(9045, literal)]))
    assert (result["disposition"], result["fields"]) == ("record_only", [])


def test_indirect_accession_requires_global_unique_record_and_exact_taxon(producer):
    case = {"subject": "kgmicrobe.strain:DSM-51449", "subject_label": "DSM 51449",
            "predicate": "biolink:subclass_of", "object": "NCBITaxon:123"}
    records = [raw(1, "CIP 8542, DSM 51449"), raw(2, "DSM 51449")]
    ambiguous = producer.make_sidecar(case, producer.index_records([case], records))
    assert (ambiguous["disposition"], ambiguous["fields"]) == ("ambiguous_join", [])
    agreeing = producer.make_sidecar(case, producer.index_records([case], records[:1]))
    assert agreeing["disposition"] == "agreeing_field"
    assert [f["value"] for f in agreeing["fields"]] == ["CIP 8542, DSM 51449", 123]
    assert agreeing["fields"][1]["ref_ids"] == []


@pytest.mark.parametrize("own_ref", [True, False])
@pytest.mark.parametrize("nested_arrays", [True, False])
def test_lpsn_name_lead_keeps_source_scope_and_own_reference(producer, own_ref, nested_arrays):
    case = {**accession_case(), "predicate": "biolink:subclass_of",
            "object": "lpsn:123", "object_label": "Example species"}
    record = raw(9045, "DSM 51449")
    lpsn = {"species": case["object_label"]}
    if own_ref:
        lpsn["@ref"] = 20215
    record["Name and taxonomic classification"] = (
        [None, {"@ref": 12, "LPSN": [None, lpsn]}] if nested_arrays else {"@ref": 12, "LPSN": lpsn}
    )
    reference = {"@id": 20215, "title": "LPSN reference"}
    record["Reference"].append(reference)
    indexed = producer.index_records([case], [record])
    result = producer.make_sidecar(case, indexed)
    assert result["disposition"] == "record_only" and result["fields"] == []
    assert result["review_status"] == "queued" and result["production_credit"] == 0
    parent = "/0/Name and taxonomic classification" + ("/1/LPSN/1" if nested_arrays else "/LPSN")
    assert result["leads"] == [{
        "role": "name_resolves_text_only", "pointer": parent + "/species",
        "value": "Example species", "ref_owner_pointer": parent if own_ref else None,
        "ref_ids": [20215] if own_ref else [],
        "refs": [{"id": 20215, "entry": reference, "pointer": "/0/Reference/1"}] if own_ref else [],
    }]
    assert "leads" not in producer.make_sidecar({**case, "object_label": "Different name"}, indexed)
    assert "leads" not in producer.make_sidecar(case, indexed + indexed)
    assert "leads" not in producer.make_sidecar(accession_case(), indexed)
