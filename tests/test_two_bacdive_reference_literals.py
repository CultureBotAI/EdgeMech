"""Guard field ownership and separate bibliography identity for the two-source comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compare_two_bacdive_reference_literals_20261210 as reader  # noqa: E402


def test_alias_cannot_replace_the_frozen_bibliography_identity():
    literal = "10.1099/ijs.0.0299-0"
    idx, strain, designation, target, candidate, pmid = reader.TARGETS[literal]
    entry = {"DOI": candidate, "Pubmed-ID": pmid, "title": "Example"}
    raw = {
        "General": {"BacDive-ID": strain},
        "Name and taxonomic classification": {"strain designation": designation, "species": "Example"},
        "Morphology": {"cell morphology": {"@ref": 10, "gram stain": "negative", "motility": "yes",
                                           "cell shape": "rod-shaped"}},
        "Reference": [{"@id": 10, "ID_cross_reference": int(target), "doi/url": "10.1128/mSphere.00237-17"}],
        "External links": {"literature": entry},
    }
    cases = [{"ordinal": i, "family": family, "occurrence_id": str(i), "row_sha256": "row"}
             for i, family in enumerate(reader.FIELD)]
    source = {"identity_status": "NEITHER_EXACT_LOOKUP_RETURNED", "current_reference_ids": [target],
              "current_originals": cases}
    joined = {r["ordinal"]: {**r, "raw_record_index": idx, "target_ids": [target], "unique_current_doi": literal,
                             "field_pointers": [f"/{idx}/Morphology/cell morphology/" + reader.FIELD[r["family"]]]}
              for r in cases}
    result = reader.compare(raw, source, literal, {(candidate, pmid)}, joined)
    assert result["current_dsmz_doi_literal"] == literal and result["strain_bibliography_doi"] == candidate
    assert result["strain_bibliography_pointer"].endswith("/literature")
    with pytest.raises(ValueError, match="Unmatched article"):
        reader.compare(raw, source, literal, {(literal, pmid)}, joined)
    with pytest.raises(ValueError, match="Original field"):
        reader.compare(raw, source, literal, {(candidate, pmid)}, {**joined, 0: {**joined[0], "raw_record_index": 1}})
    raw["Reference"][0]["ID_cross_reference"] += 1
    with pytest.raises(ValueError, match="Wrong compiler"):
        reader.compare(raw, source, literal, {(candidate, pmid)}, joined)
