"""Require exact type-strain names in the correctly labelled bibliographic and catalogue fields."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "catalog_deposits,article_deposit,accepted",
    [
        ("CGMCC 1.10998=DSM 102222", "1.10998", True),
        ("CGMCC 1.10989=DSM 102222", "1.10998", False),
        ("CGMCC 1.10998=DSM 102222", "1.10989", False),
    ],
)
def test_external_authority_agrees_on_exact_deposit(
    tmp_path, monkeypatch, catalog_deposits, article_deposit, accepted
):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("verify_terreum_7779195_bibliography_owner_20261209")
    catalog = f"""<h3>NBRC 108789: <i>Parundibacterium terreum</i></h3>
    <table><tr><th>Other Culture Collection No.</th><td>{catalog_deposits}</td></tr>
    <tr><th>Other No.</th><td>C3</td></tr>
    <tr><th>irrelevant</th><td>CGMCC 1.10998=DSM 102222</td></tr></table>
    <footer><h3>About Us</h3></footer>"""
    paper = {
        "doi": mod.DOI,
        "pmid": "23159755",
        "title": "test",
        "abstractText": f"C3(T) (=CGMCC {article_deposit}(T)=NBRC 108789(T)) representing the type strain.",
    }
    asm = {
        "accession": "GCF_014636315.1",
        "organism": {
            "organism_name": "Parundibacterium terreum",
            "infraspecific_names": {"strain": "CGMCC 1.10998"},
        },
        "assembly_info": {
            "paired_assembly": {"accession": "GCA_014636315.1"},
            "biosample": {"accession": "SAMD00244915"},
        },
    }
    values = {
        "epmc.json": json.dumps({"resultList": {"result": [paper]}}),
        "ncbi-assembly.json": json.dumps({"reports": [asm]}),
        "nbrc-108789.html": catalog,
    }
    for name, value in values.items():
        (tmp_path / name).write_bytes(value.encode())
    monkeypatch.setattr(
        mod, "SOURCES", {k: hashlib.sha256(v.encode()).hexdigest() for k, v in values.items()}
    )
    if accepted:
        assert mod.public_identity(tmp_path)["assembly"]["strain"] == "CGMCC 1.10998"
    else:
        with pytest.raises(ValueError):
            mod.public_identity(tmp_path)
