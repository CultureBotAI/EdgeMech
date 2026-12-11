"""Test physical identifier fields and explicit report PMID attribution."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pyarrow as pa
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from join_task103_citation_reports_727_20261211 import (  # noqa: E402
    FIELDS,
    digest,
    release_evidence,
    reported_pmids,
)


def test_physical_publication_endpoint_without_a_bacdive_locator():
    header = [*FIELDS, "primary_knowledge_source"]
    row = {
        "object": "doi:10.1234/A",
        "publications": "PMID:123",
        "primary_knowledge_source": "infores:lpsn",
    }
    raw = "\t".join(row.get(k, "") for k in header).encode()
    t = (1, "urn:one", digest(raw))
    table = pa.Table.from_pylist(
        [dict(row_number=1, occurrence_id=t[1], row_sha256=t[2], source_row=raw)]
    )
    source = SimpleNamespace(
        ends=[1],
        census={"source": {"header": header}, "partitions": [{"first_row": 1}]},
        shard=lambda i: (table, b"\x01"),
    )
    primary, refs = release_evidence(source, t)
    assert primary == "infores:lpsn"
    assert [(r["field"], r["literal"], r["key"]) for r in refs] == [
        ("object", "10.1234/A", "10.1234/a"),
        ("publications", "PMID:123", "123"),
    ]
    source.shard = lambda i: (table, b"\x00")
    with pytest.raises(ValueError, match="eligibility"):
        release_evidence(source, t)


def test_report_pmid_paths_preserve_roles_and_original_types():
    row = {
        "native_pmid": 123,
        "source_extent": {"pmid": "123"},
        "same_item_pmids": [{"raw": "456", "other_metadata": {"raw": "222"}}],
        "identity": {"indexed_pmid": 789},
        "raw": "111",
        "record_id": "112",
        "pmid_checked": True,
        "pmid_count": 3,
    }
    assert list(reported_pmids(row)) == [
        {"path": ["native_pmid"], "raw": 123},
        {"path": ["source_extent", "pmid"], "raw": "123"},
        {"path": ["same_item_pmids", 0, "raw"], "raw": "456"},
        {"path": ["identity", "indexed_pmid"], "raw": 789},
    ]
