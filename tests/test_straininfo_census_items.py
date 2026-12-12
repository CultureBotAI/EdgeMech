"""Check case-report scope across the record lookup and older field projection formats."""

import sys
from hashlib import sha256
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from trace_straininfo_census_items_20261212 import (  # noqa: E402
    checked_file,
    release_locators,
    report_items,
    trace_item,
)


def test_both_queries_use_the_bytes_verified_before_path_replacement(tmp_path):
    file = tmp_path / "bridge.parquet"
    columns = dict(
        row_number=[1, 2],
        occurrence_id=["a", "b"],
        bacdive_id=[4, 5],
        locator_role=["subject", "object"],
    )
    pq.write_table(pa.table(columns), file)
    snapshot = checked_file(file, sha256(file.read_bytes()).hexdigest())
    pilot, successor = {"ordinal": 1}, {"ordinal": 2}
    assert release_locators(snapshot, [pilot]) == {(1, "a", 4): ["subject"]}
    replacement = tmp_path / "other.parquet"
    pq.write_table(
        pa.table(dict(columns, locator_role=["publications", "publications"])), replacement
    )
    replacement.replace(file)
    assert release_locators(snapshot, [pilot, successor]) == {
        (1, "a", 4): ["subject"],
        (2, "b", 5): ["object"],
    }


def test_projection_preserves_absent_case_owner_and_the_numbered_doi_pointer():
    doi = "10.60712/si-id5.1"
    owner = {
        "owner": "/9/link",
        "field": "/9/link/straininfo",
        "raw_id": 5,
        "equal_numeric_id": True,
        "unique_numbered_item": True,
    }
    citation = {
        "owners": [owner],
        "item": "/9/Reference/4",
        "literal": doi,
        "doi": doi,
        "ref_id": "8",
        "registry_url": "https://straininfo.dsmz.de/strain/5",
        "span": [0, len(doi)],
    }
    item = {
        "reference_id": "8",
        "reference_pointer": citation["item"],
        "role": "reference_doi",
        "pointer": citation["item"] + "/doi~1url",
        "character_span": citation["span"],
        "raw_doi": doi,
        "normalized_doi": doi,
    }
    native = {doi: (173, 9, citation)}
    (projection,) = report_items({"raw_mentions": [item]}, True)
    projected = trace_item(*projection, native)
    assert projected["case_report_owner_reference_pointer"] is None
    assert projected["native_owner_reference_pointer"] == "/9/link/@ref"
    record = {
        "record_pointer": "/9",
        "doi_occurrences": [item],
        "record_internal_field_reference_links": [
            {"owner_pointer": "/9/link", "reference_id": "8", "ref_pointer": "/9/link/@ref"}
        ],
    }
    (standard,) = report_items({"strains": [{"bacdive_id": 173, "records": [record]}]}, False)
    assert trace_item(*standard, native)["case_report_owner_reference_pointer"] == "/9/link/@ref"
    record["record_internal_field_reference_links"][0]["ref_pointer"] = "/other-owner/@ref"
    with pytest.raises(ValueError, match="reference pointer"):
        trace_item(*standard, native)
    item["reference_pointer"] = "/9/Reference/3"
    with pytest.raises(ValueError, match="dataset item"):
        trace_item(*projection, native)
