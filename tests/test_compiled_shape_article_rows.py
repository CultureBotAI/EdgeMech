"""Check original-row and raw-bibliography scope of shape compilation overlays."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import compiled_shape_article_rows_20261210 as shapes  # noqa: E402

DOI = "10.1234/example"
FIELD = "/3/Morphology/cell morphology/cell shape"


def row():
    owner = FIELD.rsplit("/", 1)[0]
    return {
        "row_number": 17,
        "occurrence_id": "one",
        "row_sha256": "hash",
        "object": "shape",
        "raw_record_indices": [3],
        "disposition": "absent_or_incompatible_literal_cell_shape",
        "computed_original_article_doi": None,
        "literal_compiler_source_paths": [
            {
                "field_pointer": FIELD,
                "owner_pointer": owner,
                "ref_pointer": owner + "/@ref",
                "entry_raw_reference_id": 4,
                "field_raw_reference_id": 4,
                "reference_id": "4",
                "pointer": "/3/Reference/1/doi~1url",
                "reference_pointer": "/3/Reference/1",
                "role": "reference_doi",
                "normalized_doi": shapes.COMPILER,
                "raw_token": shapes.COMPILER,
            }
        ],
        "retained_shape_by_pointer": {FIELD: "round"},
        "compilation_row_candidates": [
            {"data_row": 5, "fields": {"cell shape": "cocci", "article doi": DOI}}
        ],
        "separate_same_record_bibliography_for_computed_doi": [],
    }


def run(base, spelling=(), compact=(), **kwargs):
    return shapes.shape_rows(
        json.dumps(base).encode(), {"leads": spelling}, {"leads": compact}, **kwargs
    )


def correction(base):
    return {
        key: base[key]
        for key in ("occurrence_id", "row_sha256", "object", "retained_shape_by_pointer")
    } | {"ordinal": 17}


def test_literal_lead_needs_exact_own_bibliography():
    r = row()
    assert run(r)[0]["bibliography"] == "unassessed"
    r.update(disposition=shapes.LITERAL_MATCH, computed_original_article_doi=DOI)
    assert run(r)[0]["bibliography"] == "absent"
    mention = {
        "normalized_doi": DOI,
        "raw_token": DOI,
        "role": "bibliography_doi",
        "pointer": "/3/External links/literature/2/DOI",
        "reference_pointer": None,
    }
    r["separate_same_record_bibliography_for_computed_doi"] = [mention]
    (found,) = run(r, ordinal=17)
    assert (found["tier"], found["bibliography"], found["dataset_row"]) == ("strict", "present", 5)
    mention["pointer"] = "/4/External links/literature/2/DOI"
    with pytest.raises(ValueError, match="bibliography"):
        run(r)


def test_spelling_agreement_has_unknown_bibliography():
    r = row()
    lead = correction(r) | {
        "original_literal_disposition": r["disposition"],
        "normalized_doi": DOI,
        "source_reference_paths": r["literal_compiler_source_paths"],
        "source_data_row": 5,
        "compiled_literal": "cocci",
        "compiled_doi_literal": DOI,
        "preexisting_raw_target_dois": [DOI],
    }
    (found,) = run(r, [lead])
    assert found["dataset_article_cell"] == DOI and found["bibliography"] == "unassessed"
    with pytest.raises(ValueError, match="candidate row"):
        run(r, [lead | {"source_data_row": 999}])
    with pytest.raises(ValueError, match="original"):
        run(r, [lead | {"row_sha256": "different"}])


def test_compact_can_identify_separate_physical_dataset_row():
    r = row()
    lead = correction(r) | {
        "dataset_row": 9,
        "doi": DOI,
        "dataset_fields": {"article doi": " doi: " + DOI},
        "literal_compiler_source_paths": r["literal_compiler_source_paths"],
        "raw_record_index": 3,
        "prior_disposition": r["disposition"],
        "same_record_doi_mentions": [{"normalized_doi": DOI, "role": "reference_doi"}],
    }
    (found,) = run(r, compact=[lead])
    assert found["dataset_row"] == 9 and found["bibliography"] == "absent"
    with pytest.raises(ValueError, match="article cell"):
        run(r, compact=[lead | {"doi": "10.2345/another"}])
    with pytest.raises(ValueError, match="Overlapping"):
        run(r, [lead], [lead])


def test_field_owner_must_match_the_enrolled_record():
    r = row()
    r["literal_compiler_source_paths"][0]["entry_raw_reference_id"] = 7
    with pytest.raises(ValueError, match="compiler reference"):
        run(r)


def test_pilot_in_another_family_but_no_dangling_overlay():
    r = row()
    assert run(r, ordinal=18) == []
    with pytest.raises(ValueError, match="absent from base"):
        run(r, spelling=[{"ordinal": 18}], ordinal=18)
