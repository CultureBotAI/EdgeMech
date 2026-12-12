"""Source and reference scope for a species-summary mapping, EdgeMech #321, 2026-12-12."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))

from append_species_mapping_citation_20261212 import species_mapping_context


def table(row):
    return ("\t".join(row) + "\n" + "\t".join(row.values()) + "\n").encode()


@pytest.fixture
def inputs():
    native = {
        "tax_name": "Example species",
        "record_keys": ["tax_name", "summaries"],
        "physical_jsonl_line": 9,
        "raw_line_sha256": "a" * 64,
        "within_record_pointer": "/summaries/2",
        "archive": {"name": "source"},
        "source_item": {
            "name": "utilizes: example",
            "is_discrete": True,
            "num_observations": 1,
            "unique_databases": 1,
            "majority_label": "true: (100%)",
            "percentages": {"true": 100.0},
        },
    }
    producer = dict(
        primary_knowledge_source="infores:metatraits",
        subject="taxon:1",
        predicate="P:1",
        object="FOOD:2",
        publications="",
    )
    citation_columns = dict.fromkeys(
        (
            "publications",
            "source_assertion_id",
            "source_citation",
            "source_citation_base64",
            "source_column",
            "source_record",
        ),
        "",
    )
    released = table(dict(producer, **citation_columns, prego_evidence="", prego_evidence_url=""))
    mapping = dict(
        subject_label="utilizes: example",
        object_id="FOOD:2",
        object_label="example",
        emit_predicate="P:1",
        emit_category="biolink:Food",
        predicate_id="skos:exactMatch",
        source_dataset="metatraits",
    )
    context = {
        "release_nodes": [
            dict(id="taxon:1", name="Example species"),
            dict(id="FOOD:2", name="example", category="biolink:Food"),
        ],
        "producer_publications": "",
        "released_citation_fields": citation_columns,
        "predicate_term": dict(ID="P:1"),
        "taxonomic_catalogue": dict(
            genus_name="Example", sp_epithet="species", reference="type paper"
        ),
    }
    files = {
        "neutral/NATIVE-SUMMARY.json": json.dumps(native).encode(),
        "neutral/RELEASE.tsv": released,
        "neutral/PRODUCER.tsv": table(producer),
        "neutral/CURATED-MAPPING.tsv": table(mapping),
        "neutral/ENDPOINTS-AND-CITATIONS.json": json.dumps(context).encode(),
    }
    return files, {"row_sha256": hashlib.sha256(released.splitlines(keepends=True)[1]).hexdigest()}


def test_taxon_publication_is_recorded_separately(inputs):
    result = species_mapping_context(*inputs)
    assert result["cited_taxon_catalogue"]["reference"] == "type paper"
    assert result["immediate_publication_identifiers"] == []
    assert result["summary_pointer"] == "/summaries/2"


def test_summary_with_own_identifier_cannot_use_empty_citation_route(inputs):
    files, identity = inputs
    native = json.loads(files["neutral/NATIVE-SUMMARY.json"])
    native["source_item"]["doi"] = "10.1000/example"
    files["neutral/NATIVE-SUMMARY.json"] = json.dumps(native).encode()
    with pytest.raises(ValueError, match="citation or summary field"):
        species_mapping_context(files, identity)


def test_mapping_cannot_substitute_a_different_endpoint(inputs):
    files, identity = inputs
    files["neutral/CURATED-MAPPING.tsv"] = files["neutral/CURATED-MAPPING.tsv"].replace(
        b"FOOD:2", b"FOOD:7"
    )
    with pytest.raises(ValueError, match="object"):
        species_mapping_context(files, identity)
