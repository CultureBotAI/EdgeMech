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
