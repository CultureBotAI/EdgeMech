"""Keep an assembly's cited field, namespace and version distinct from a record-wide bibliography."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("trace_unchecked_authored_fields_20261210")


def record(accession, database="ncbi"):
    return {
        "Sequence information": {
            "Genome sequences": {"@ref": 16, "accession": accession, "database": database}
        },
        "External links": {"culture collection no.": "COL 443, OTHER 78", "@ref": 16},
        "Reference": [
            {"@id": 16, "doi/url": "https://example.org/collections"},
            {"@id": 19, "doi/url": "10.1000/wrong"},
        ],
    }


def citations():
    return {
        "doi_occurrences": [
            {
                "role": "bibliography_doi",
                "reference_pointer": None,
                "normalized_doi": "10.1000/other",
            },
            {
                "role": "reference_doi",
                "reference_id": "19",
                "reference_pointer": "/0/Reference/1",
                "normalized_doi": "10.1000/wrong",
            },
        ]
    }


@pytest.mark.parametrize(
    "accession,paired,kind",
    [
        ("GCF_1234.1", [], "exact_released_versioned_accession"),
        ("GCF_1234", [], "same_namespace_base_version_unrecorded"),
        ("GCA_1234.1", ["GCA_1234.1"], "externally_paired_versioned_accession"),
        ("GCA_1234", ["GCA_1234.1"], "externally_paired_base_version_unrecorded"),
        ("GCF_1234.2", [], None),
        ("GCA_1234", [], None),
        ("X", [], None),
    ],
)
def test_assembly_precision(reader, accession, paired, kind):
    matches = reader.assembly_fields(record(accession), 0, "GCF_1234.1", paired, citations())
    if kind is None:
        assert matches == []
    else:
        assert len(matches) == 1 and matches[0]["accession_evidence"] == kind
        assert matches[0]["references"][0]["items"][0]["typed_doi_mentions"] == []


def test_ambiguous_reference_and_nontarget_database(reader):
    raw = record("GCF_1234.1")
    raw["Reference"].append({"@id": 16})
    result = reader.assembly_fields(raw, 0, "GCF_1234.1", [], citations())
    assert result[0]["disposition"] == "matching_field_without_unique_reference"
    assert not reader.assembly_fields(
        record("GCF_1234.1", "other"), 0, "GCF_1234.1", [], citations()
    )


def test_explicit_deposit_requires_literal_token_and_own_reference(reader):
    raw = record("GCA_1234")
    hit = reader.collection_owner(raw, 0, "kgmicrobe.strain:COL-443", citations())
    assert hit["field_pointer"] == "/0/External links/culture collection no."
    assert hit["references"][0]["items"][0]["doi_or_url"] == "https://example.org/collections"
    assert (
        reader.collection_owner(raw, 0, "kgmicrobe.strain:COL-44", citations())[
            "matching_field_count"
        ]
        == 0
    )


def test_paired_assemblies_need_explicit_identity_and_one_endpoint(reader):
    report = b"# GenBank assembly accession: GCA_11.1\n# RefSeq assembly accession: GCF_22.2\n# RefSeq assembly and GenBank assemblies identical: yes\n"
    assert reader.paired_accessions(report, "GCF_22.2") == ["GCA_11.1"]
    for data, query in (
        (report.replace(b"yes", b"no"), "GCF_22.2"),
        (report, "GCF_22.1"),
        (report + report, "GCF_22.2"),
    ):
        with pytest.raises(ValueError):
            reader.paired_accessions(data, query)


def test_numeric_reference_normalization_preserves_duplicate_and_pmid_fields(reader):
    raw = record("GCF_1234")
    raw["External links"]["@ref"] = " 0016 "
    raw["Reference"][0]["Pubmed-ID"] = "22"
    raw["Reference"][0]["pubmed"] = 33
    hit = reader.collection_owner(raw, 0, "kgmicrobe.strain:COL-443", citations())
    assert hit["references"][0]["items"][0]["pmid_fields"] == {"Pubmed-ID": "22", "pubmed": 33}
    raw["Reference"].append({"@id": "00016"})
    ambiguous = reader.collection_owner(raw, 0, "kgmicrobe.strain:COL-443", citations())
    assert ambiguous["disposition"] == "matching_field_without_unique_reference"


def test_datasets_requires_explicit_versioned_pair_and_precise_count(reader):
    pair = {"accession": "GCA_123.9", "status": "suppressed"}
    report = {
        "accession": "GCF_123.2",
        "paired_accession": "GCA_123.9",
        "assembly_info": {"paired_assembly": pair},
    }
    source = {"total_count": 1, "reports": [report]}
    assert reader.datasets_pair(source) == ("GCF_123.2", "GCA_123.9", "suppressed")
    for count in (True, 2):
        with pytest.raises(ValueError):
            reader.datasets_pair({**source, "total_count": count})
    for incompatible in ("GCA_123", "GCF_123.9", "GCA_999.9"):
        with pytest.raises(ValueError):
            reader.datasets_pair(
                {**source, "reports": [{**report, "paired_accession": incompatible}]}
            )
