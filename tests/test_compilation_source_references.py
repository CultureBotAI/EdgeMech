"""Keep unresolved, cross-record and ambiguous BacDive references distinct."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))

from trace_compilation_source_references_20261210 import compare  # noqa: E402


def test_repeated_local_number_cannot_be_promoted_by_another_records_doi():
    field = "/3/Morphology/cell morphology/gram stain"
    doi = "10.1000/example"
    row = dict(ordinal=1, occurrence_id="id", row_sha256="hash", family="gram",
               tier="unresolved", article_doi=None, field_pointers=[field])
    fields = {field: {"compiler_links": [{"matching_owner_ids": 1, "targets": [{"key": "17"}]}]}}
    targets = {"17": [{"record_index": 3, "doi_keys": []},
                      {"record_index": 3, "doi_keys": [doi]},
                      {"record_index": 4, "doi_keys": [doi]}]}
    result = compare(row, fields, targets, {3: {doi: ["/3/External links/literature/DOI"]}})
    assert result["ambiguous_local_binding"]
    assert result["ambiguous_same_record_dois"] == [doi]
    assert result["same_record_dois"] == result["other_record_only_dois"] == []
    assert not result["other_record_only_with_own_bibliography"]

    targets["17"] = targets["17"][2:]
    result = compare(row, fields, targets, {3: {doi: ["/3/External links/literature/DOI"]}})
    assert not result["same_record_dois"]
    assert result["other_record_only_dois"] == [doi]
    assert result["other_record_only_with_own_bibliography"][doi] == ["/3/External links/literature/DOI"]
