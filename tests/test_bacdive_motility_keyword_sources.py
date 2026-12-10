"""Check keyword ownership, missing morphology, and physical row identity for the #763 audit."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_bacdive_motility_keywords_20261210 as audit  # noqa: E402


class Mapping:
    bacdive_metpo_tree = {"METPO:1000870": "tag parent"}

    def _build_keyword_map_from_record(self, record, config):
        return {"motile": {"curie": audit.TARGET, "predicate": audit.PREDICATE}}

    def _phenotype_mapping(self, word, parent, path):
        assert path == "General.keywords"
        return {"curie": audit.TARGET} if word == "motile" else None


def test_separate_keyword_reference_from_parent_and_other_record_items():
    record = {
        "General": {"keywords": ["other", "motile"], "@ref": 7},
        "Reference": [{"@id": 8, "doi/url": "unrelated"}, {"@id": 7, "doi/url": "catalogue"}],
    }
    row = audit.source_row(record, 3, Mapping(), {})
    assert row["keyword_routes"] == [
        {
            "keyword_map_predicate": audit.PREDICATE,
            "keyword_map_target": audit.TARGET,
            "literal": "motile",
            "pointer": "/3/General/keywords/1",
            "shared_tag_path_target": audit.TARGET,
        }
    ]
    assert row["general_parent_reference_items"] == [
        {"id": 7, "pointer": "/3/Reference/1", "raw_doi_or_url": "catalogue"}
    ]
    record["General"]["keywords"] = []
    assert audit.source_row(record, 3, Mapping(), {})["keyword_routes"] == []


@pytest.mark.parametrize("shape", [{"motility": "yes"}, [{"motility": "no"}]])
def test_held_cohort_cannot_include_literal_cell_morphology_motility(shape):
    with pytest.raises(ValueError, match="literal morphology"):
        audit.source_row(
            {"General": {"keywords": ["motile"]}, "Morphology": {"cell morphology": shape}},
            3,
            Mapping(),
            {},
        )


def test_physical_match_requires_signed_source_predicate_and_subject(tmp_path):
    path = tmp_path / "edges.tsv"
    row = "\t".join(
        ["kgmicrobe.strain:bacdive_7", audit.PREDICATE, audit.TARGET, "rel", audit.SOURCE, "record"]
    )
    data = (
        "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"
        + row.replace(audit.SOURCE, "other")
        + "\n"
        + row
        + "\n"
        + row
        + "\n"
    ).encode()
    path.write_bytes(data)
    selected = {2: {"bacdive_id": 7}}
    matches = audit.physical(path, audit.digest(data), selected, False)[2]
    assert [r["physical_line"] for r in matches] == [3, 4]
    assert audit.physical(path, audit.digest(data), selected, True)[2] == matches[:1]
    with pytest.raises(ValueError, match="Wrong physical release"):
        audit.physical(path, audit.digest(data), {1: {"bacdive_id": 7}}, True)


def test_private_pilot_rejects_public_permissions_and_symlinks(tmp_path):
    original = tmp_path / "pilot"
    original.write_bytes(b"sealed")
    original.chmod(0o644)
    with pytest.raises(ValueError, match="Expected private file"):
        audit.private_bytes(original)
    original.chmod(0o600)
    assert audit.private_bytes(original) == b"sealed"
    linked = tmp_path / "other"
    linked.symlink_to(original)
    with pytest.raises(OSError):
        audit.private_bytes(linked)
