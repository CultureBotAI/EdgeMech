"""Source/graph boundaries for Long and Gu's nonbinary acid-test observations."""

import hashlib
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_pickle_native_acid_signs")


def test_nonbinary_source_can_have_a_weak_cell_without_a_released_endpoint(audit):
    item = {
        "metabolite": "D-mannose",
        "Chebi-ID": 16024,
        "kind of utilization tested": "builds acid from",
        "utilization activity": "+/-",
        "@ref": 68136,
    }
    record = {
        "Name and taxonomic classification": {"strain designation": "244-4"},
        "Physiology and metabolism": {"metabolite utilization": [{}, item]},
        "Reference": [{"@id": 68136, "doi/url": audit.DOI}],
    }
    tables = {"244-4": (9, 1, 1, {"d-mannose": ("D-Mannose", ["+w"])})}
    rows = list(audit.field_rows(166158, record, tables, {}, {}))
    assert len(rows) == 1
    result = dict(zip(audit.COLUMNS, rows[0], strict=True))
    assert result["utilization_index"] == 1
    assert result["native_sign"] == "+/-"
    assert result["table_cell"] == "+w"
    assert result["producer_hits"] == result["release_hits"] == ""
    record["Reference"].append({"@id": 68136, "doi/url": "other"})
    with pytest.raises(ValueError, match="Unresolved field reference"):
        list(audit.field_rows(166158, record, tables, {}, {}))


@pytest.mark.parametrize("release,position", [(True, 1), (False, 2)])
def test_index_preserves_endpoint_direction_predicate_source_and_coordinates(
    audit, tmp_path, release, position
):
    source = tmp_path / "edges.tsv"
    subject = "kgmicrobe.strain:bacdive_166158"
    source.write_text(
        "subject\tpredicate\tobject\trelation\tprimary\tother\n"
        f"{subject}\tother-predicate\tCHEBI:1\tR\tother-source\t\n"
        f"CHEBI:1\tP\t{subject}\tR\tother-source\t\n"
        f"{subject}0\tP\tCHEBI:2\tR\tother-source\t\n"
    )
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert dict(audit.index_endpoints(source, digest, {166158}, release)) == {
        (166158, "CHEBI:1"): [f"{position}|other-predicate|other-source"]
    }
    with pytest.raises(ValueError, match="digest"):
        audit.index_endpoints(source, "wrong", {166158}, release)


@pytest.mark.parametrize(
    "ident,name,paper,route",
    [
        (15963, "ribitol", "D-Adonitol", "chemical_synonym"),
        (58143, "5-dehydro-D-gluconate", "5-Ketogluconate", "paper_configuration_unspecified"),
        (16808, "2-dehydro-D-gluconate", "5-Ketogluconate", "no_matching_table_label"),
        (320061, "methyl alpha-D-glucopyranoside", "Methyl a-D-glucopyranoside", "rendered_anomer"),
    ],
)
def test_table_name_extent(audit, ident, name, paper, route):
    record = {
        "Name and taxonomic classification": {"strain designation": "244-4"},
        "Physiology and metabolism": {
            "metabolite utilization": [
                {
                    "metabolite": name,
                    "Chebi-ID": ident,
                    "kind of utilization tested": "builds acid from",
                    "utilization activity": "+",
                    "@ref": 68136,
                }
            ]
        },
        "Reference": [{"@id": 68136, "doi/url": audit.DOI}],
    }
    tables = {"244-4": (9, 1, 1, {paper.casefold(): (paper, ["+"])})}
    result = dict(
        zip(audit.COLUMNS, next(audit.field_rows(166158, record, tables, {}, {})), strict=True)
    )
    assert result["table_name_evidence"] == route
    assert result["table_cell"] == ("" if route == "no_matching_table_label" else "+")
