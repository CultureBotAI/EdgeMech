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


def test_full_gate_requires_a_reproduced_mapping_pilot(tmp_path):
    header = "subject\tpredicate\tobject\tprimary_knowledge_source\n"
    values = ["s\tp\to\tinfores:external\n", "EC:1\tbiolink:has_input\tCHEBI:2\tinfores:bacdive\n"]
    release = tmp_path / "edges.tsv"
    release.write_text(header + "".join(values))
    rows = {
        n: {"ordinal": n, "row_sha256": residual.digest(line.encode()), "occurrence_id": str(n),
            "graph": dict(zip(header.rstrip().split("\t"), line.rstrip().split("\t"), strict=True))}
        for n, line in enumerate(values, 1)
    }
    mapping = {("EC:1", "CHEBI:2"): [{"line": 2}]}
    edges = {("EC:1", "CHEBI:2"): [{"ordinal": 1}]}
    inputs = rows, release, mapping, edges
    external = residual.encoded(residual.render(*inputs, 1))
    with pytest.raises(ValueError, match="authenticated kit mapping"):
        residual.verify_pilot(external, *inputs)
    genuine = residual.render(*inputs, 2)
    residual.verify_pilot(residual.encoded(genuine), *inputs)
    genuine["rows"][0]["mappings"] = []
    with pytest.raises(ValueError, match="does not reproduce"):
        residual.verify_pilot(residual.encoded(genuine), *inputs)
