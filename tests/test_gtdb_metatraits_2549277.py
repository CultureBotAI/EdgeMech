"""Focused controls for the single WSM2073 citation and observation scopes."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_gtdb_metatraits_2549277_context_20261209 as verifier  # noqa: E402


def example():
    evidence = {
        "release": {
            "data_ordinal": verifier.ORDINAL,
            "occurrence_id": verifier.OCC,
            "original_row_sha256": verifier.ROW,
            "eligible": True,
        },
        "gtdb_members": {
            "cluster_assemblies": 17,
            "cluster_taxids": 17,
            "target": {
                "ncbi_taxid": "754035",
                "ncbi_strain_identifiers": "WSM2073",
                "accession": "RS_GCF_000230995.2",
                "ncbi_genbank_assembly_accession": "GCA_000230995.3",
            },
        },
        "bacdive": {
            "bacdive_id": 133469,
            "index": 56433,
            "numeric": {"id": 754035, "level": "strain"},
            "deposits": [{"literal": "LMG 24608, HAMBI 3006, WSM 2073"}],
            "record_doi_mentions": [{"role": "reference_doi", "doi": f"r{i}"} for i in range(4)]
            + [{"role": "bibliography_doi", "doi": f"b{i}"} for i in range(4)]
            + [
                {"role": "bibliography_doi", "doi": verifier.PAPER_DOI},
                {"role": "record_doi", "doi": "v"},
            ],
            "shape_owners": [
                {
                    "reference_entries": [
                        {"id": 29081, "doi_mentions": [{"doi": "10.1128/msphere.00237-17"}]}
                    ]
                }
            ],
        },
        "raw_summary": {
            "source_keys": ["summaries", "tax_name"],
            "shape": [{"percentages": {"rod-shaped": 100.0}}],
        },
        "producer": {
            "cells": [
                "NCBITaxon:754035",
                "biolink:has_phenotype",
                "METPO:1000666",
                "RO:0002200",
                "infores:gtdb-metatraits",
                "",
                "",
                "0.0",
            ]
        },
    }
    return evidence


def test_strain_context_preserves_species_observation_uncertainty():
    result = verifier.decision(example(), {"global_prior_union": 100, "original_eligible": 170})
    assert result["candidate_union_including_this_one"] == 101
    assert "unresolved" in result["native_species_observation_strain_owner"]
    assert result["possible_native_observation_donor_count"] is None
    assert result["retained_gtdb_cluster_assembly_count"] == 17
    assert result["raw_field_paper_read"] is False
    assert result["scientific_review_credit"] == 0


def test_other_deposit_or_assembly_member_fails():
    evidence = example()
    evidence["bacdive"]["deposits"][0]["literal"] = "WSM 2073"
    with pytest.raises(ValueError, match="deposits"):
        verifier.decision(evidence, {})
    evidence = example()
    evidence["gtdb_members"]["target"]["ncbi_strain_identifiers"] = "other"
    with pytest.raises(ValueError, match="strain member"):
        verifier.decision(evidence, {})


def test_field_paper_and_record_paper_cannot_be_interchanged():
    evidence = example()
    reference = evidence["bacdive"]["shape_owners"][0]["reference_entries"][0]
    reference["doi_mentions"][0]["doi"] = verifier.PAPER_DOI
    with pytest.raises(ValueError, match="DOI roles"):
        verifier.decision(evidence, {})


def test_different_article_bytes_are_rejected():
    with pytest.raises(ValueError, match="SHA256"):
        verifier.paper(b"<article/>")


def test_compilation_lookalike_strains_do_not_supply_the_deposit(monkeypatch):
    import check_wsm2073_shape_compilation_20261209 as check

    lines = [
        check.COLUMNS,
        ("Mesorhizobium", "australicum", "WSM2073T", "LMG24608T|HAMBI3006T", "rod", check.PRIMARY),
        ("Mesorhizobium", "other", "WSM20730", "LMG246081|HAMBI30063", "rod", "another"),
    ]
    data = ("\n".join("\t".join(r) for r in lines) + "\n").encode()
    monkeypatch.setattr(check, "TABLE_SHA", check.sha(data))
    assert [r["data_row"] for r in check.source_rows(data)] == [1]
    with pytest.raises(ValueError):
        check.source_rows(data + b"changed")


def test_deposits_must_precede_the_next_species_description(monkeypatch):
    from types import SimpleNamespace

    import check_wsm2073_shape_compilation_20261209 as check

    monkeypatch.setattr(check, "PDF_SHA", check.sha(b"pdf"))
    shape = "Description of Mesorhizobium australicum sp. nov.\nCells are Gram-negative rods."
    deposits = "The type strain, WSM2073T (=LMG 24608T=HAMBI 3006T)"
    next_species = "Description of Mesorhizobium opportunistum sp. nov."
    for page in (deposits + "\n" + next_species, next_species + "\n" + deposits):
        text = (shape + "\f" + page + "\f").encode()
        monkeypatch.setattr(check.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=text))
        if page.startswith(deposits):
            result = check.primary_locations(b"pdf")
            start, end = result["type_span_in_page"]
            assert page[start:end] == deposits
        else:
            with pytest.raises(ValueError):
                check.primary_locations(b"pdf")


def test_node_header_binds_names_and_categories():
    import check_wsm2073_shape_compilation_20261209 as check

    header = (
        b"id\tcategory\tname\tdescription\txref\tprovided_by\tsynonym\tdeprecated\tsame_as"
        b"\tattribute_type_evidence\tattribute_type_rationale\tattribute_type_source\thas_attribute_type\n"
    )
    assert check.node_header(header)[:3] == ["id", "category", "name"]
    with pytest.raises(ValueError):
        check.node_header(header.replace(b"category\tname", b"name\tcategory"))
