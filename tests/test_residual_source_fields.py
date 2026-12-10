"""Preserve paper-independent kit mapping multiplicity and earlier field coverage."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_residual_source_fields_20261210 as residual  # noqa: E402


def test_duplicate_mapping_sources_and_corrected_target():
    header = "EC_ID\tCHEBI_ID\tkit\n"
    raw = (header + "EC:1\tCHEBI:2\tfirst\nEC:1\tCHEBI:2\tsecond\nEC:1\tCHEBI:3\tthird\n").encode()
    source = {"EC_ID": "EC:1", "CHEBI_ID": "CHEBI:3", "kit": "third"}
    emission = {"subject": "EC:1", "object": "CHEBI:2"}
    audit = ("source_line\tsource_sha256\tpolicy_sha256\tsource_row_json\temitted_edge_json\tcorrection_id\n"
             f"4\tm\tp\t{json.dumps(source)}\t{json.dumps(emission)}\tc\n").encode()
    rows = residual.mapping_index(raw, audit, "m", "p")[("EC:1", "CHEBI:2")]
    assert [(r["line"], r["correction"], r["source"]["CHEBI_ID"]) for r in rows] == [
        (2, None, "CHEBI:2"), (3, None, "CHEBI:2"), (4, "c", "CHEBI:3")
    ]
    with pytest.raises(ValueError, match="another physical"):
        residual.mapping_index(raw, audit.replace(b"third", b"second"), "m", "p")


def test_prior_exact_binding_excluded_and_occurrence_identity_checked():
    old = {"ordinal": 7, "occurrence_id": "x", "row_sha256": "h"}
    roster = {"rows": [old]}
    fields = {"rows": [{**old, "bindings": []}]}
    earlier = {"rows": [{**old, "field": {"disposition": residual.APPROVED}}]}
    assert residual.select_rows(roster, fields, earlier) == {}
    wrong = {"rows": [{**earlier["rows"][0], "occurrence_id": "y"}]}
    with pytest.raises(ValueError, match="identity"):
        residual.select_rows(roster, fields, wrong)
