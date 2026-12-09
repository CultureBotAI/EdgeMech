"""Check the separate paper, table-row, versioned assembly and inherited-ledger boundaries."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def module(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("assign_two_external_deposit_citations_20261209")


def sources(
    directory,
    current="Affinundibacterium amnicola",
    deposit="KCTC 52442",
    strain="KCTC 52442",
    paper_deposit="KCTC 52442",
):
    article = f"""<top><PMID>29058644</PMID><ArticleId IdType="doi">10.1099/ijsem.0.002422</ArticleId>
    <AbstractText>with KYPY9T (=BCRC 81009T=LMG 29730T={paper_deposit}T) as the type strain.</AbstractText></top>"""
    table = f"""<article><article-meta><article-id pub-id-type="doi">10.1099/ijsem.0.006989</article-id></article-meta>
    <table-wrap id="IT1"><table><tr><td>{current} nomenclature</td><td>comb. nov. [basonym: Undibacterium amnicola]</td>
    <td>KYPY9 (=BCRC 81009={deposit})</td></tr>
    <tr><td>Unrelated species</td><td>comb. nov.</td><td>KYPY9 (=BCRC 81009=KCTC 52442)</td></tr></table></table-wrap></article>"""
    metadata = {
        "reports": [
            {
                "accession": "GCF_014284275.1",
                "assembly_info": {
                    "paired_assembly": {"accession": "GCA_014284275.1"},
                    "biosample": {"accession": "SAMN15770458"},
                },
                "organism": {"infraspecific_names": {"strain": strain}},
            }
        ]
    }
    data = {
        "original-pubmed.xml": article,
        "validation.xml": table,
        "ncbi-original.json": json.dumps(metadata),
    }
    for name, value in data.items():
        (directory / name).write_text(value)
    return {
        "source_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in data.items()},
        "gtdb": {
            "accession": "RS_GCF_014284275.1",
            "ncbi_genbank_assembly_accession": "GCA_014284275.1",
            "ncbi_biosample": "SAMN15770458",
            "ncbi_strain_identifiers": "KCTC 52442",
        },
    }


def test_table_is_external_only(module, tmp_path):
    found = module.check_authority(module.AMNICOLA, tmp_path, sources(tmp_path))
    assert found["primary_doi"] == "10.1099/ijsem.0.002422"
    assert found["separately_acquired_authority_dois"] == ["10.1099/ijsem.0.006989"]


@pytest.mark.parametrize(
    "setting",
    [
        dict(deposit="KCTC 52424"),
        dict(strain="KCTC 52424"),
        dict(paper_deposit="KCTC 52424"),
        dict(current="Wrong genus"),
    ],
)
def test_mismatched_authority_or_neighbour_is_inadequate(module, tmp_path, setting):
    with pytest.raises(ValueError):
        module.check_authority(module.AMNICOLA, tmp_path, sources(tmp_path, **setting))


def test_inherited_layer_cardinality_and_duplicate_identity(module):
    with pytest.raises(ValueError, match="predecessor"):
        module.merged_history({}, {}, [{"added_occurrences": []}, {}, {}])
    with pytest.raises(ValueError, match="prior assignment"):
        module.add_layer({1: {"occurrence_id": "same"}}, {}, {1: {"occurrence_id": "same"}}, {})
