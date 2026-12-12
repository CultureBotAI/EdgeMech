"""Task177 citation-role controls for a bibliographically empty species summary, 2026-12-12."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))

from append_metatraits_summary_citation_20261212 import (
    SUMMARY_FIELDS,
    citation_context,
    projected_row,
)


def evidence():
    shared = "primary_knowledge_source\tpublications"
    source = "infores:gtdb-metatraits\t"
    producer = f"{shared}\n{source}\n".encode()
    release = f"{shared}\tprego_evidence\tprego_evidence_url\tsource_citation\tsource_citation_base64\n{source}\t\t\t\t\n".encode()
    return {
        "neutral/RELEASE.tsv": release,
        "neutral/PRODUCER.tsv": producer,
        "neutral/PRODUCER-SOURCE.json": json.dumps(
            {
                "producer_row_sha256": projected_row(producer)[1],
                "producer_member_sha256": "a" * 64,
                "producer_tsv_line": 1534398,
            }
        ).encode(),
        "neutral/SPECIES-SUMMARY.json": json.dumps(
            {
                "source_item": dict.fromkeys(SUMMARY_FIELDS),
                "summary_pointer": "/summaries/145",
                "physical_jsonl_line": 30160,
                "archive": "gtdb_species_summary.jsonl.gz",
                "archive_sha256": "b" * 64,
                "raw_line_sha256": "c" * 64,
            }
        ).encode(),
    }


def evaluate(files):
    return citation_context(files, {"row_sha256": projected_row(files["neutral/RELEASE.tsv"])[1]})


def test_summary_citation_extent():
    result = evaluate(evidence())
    assert result["summary_pointer"] == "/summaries/145"
    assert result["immediate_publication_identifier_fields"] == []
    assert result["producer_line"] == 1534398


def test_rejects_new_native_citation_field():
    files = evidence()
    item = json.loads(files["neutral/SPECIES-SUMMARY.json"])
    item["source_item"]["doi"] = "10.1000/example"
    files["neutral/SPECIES-SUMMARY.json"] = json.dumps(item).encode()
    with pytest.raises(ValueError, match="citation schema"):
        evaluate(files)


def test_rejects_nonempty_release_citation():
    files = evidence()
    blob = files["neutral/RELEASE.tsv"]
    files["neutral/RELEASE.tsv"] = blob.removesuffix(b"\t\t\n") + b"\tDOI:10.1000/example\t\n"
    with pytest.raises(ValueError, match="citation cells"):
        evaluate(files)


def test_rejects_different_producer_row():
    files = evidence()
    files["neutral/PRODUCER.tsv"] = files["neutral/PRODUCER.tsv"].replace(
        b"gtdb-metatraits", b"other"
    )
    with pytest.raises(ValueError, match="producer row"):
        evaluate(files)
