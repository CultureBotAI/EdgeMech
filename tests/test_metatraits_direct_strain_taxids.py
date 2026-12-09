"""Regression controls for the metadata-only direct strain taxon screen."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import screen_metatraits_direct_strain_taxids_20261209 as screen  # noqa: E402


def test_only_exact_current_endpoints_and_identity_predicates(tmp_path):
    path = tmp_path / "edges.tsv"
    path.write_bytes(
        b"subject\tpredicate\tobject\toriginal_object\n"
        b"NCBITaxon:2\tbiolink:subclass_of\tNCBITaxon:2\tNCBITaxon:3\n"
        b"node:x\tbiolink:close_match\tNCBITaxon:1\t\n"
        b"node:x\tbiolink:broad_match\tNCBITaxon:5\t\n"
        b"NCBITaxon:6\tbiolink:narrow_match\tnode:x\t\n"
        b"node:x\tbiolink:related_to\tNCBITaxon:2\t\n"
        b"node:x\tbiolink:subclass_of\tNCBITaxon:02\t\n"
        b"kg:NCBITaxon:4\tbiolink:subclass_of\tN:1\t\n"
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    all_ids, identity, stats = screen.count_targets(path, digest, None)
    assert all_ids == {2: 2, 1: 1, 5: 1, 6: 1}
    assert identity == {2: 1, 1: 1, 5: 1, 6: 1}
    assert stats["taxonomic_or_mapping_source_rows_all"] == 6
    assert stats["taxonomic_or_mapping_rows_with_selected_direct_endpoint"] == 4
    assert screen.count_targets(path, digest, 1)[0] == {1: 1}
    with pytest.raises(ValueError, match="digest"):
        screen.count_targets(path, "0" * 64, 2)


def source(index, levels, roles):
    return json.dumps(
        {
            "record_index": index,
            "bacdive_id": index + 1,
            "numeric": [
                {"owner": "/test", "id_pointer": "/test/id", "id": 2, "level": level}
                for level in levels
            ],
            "record_doi_inventory": [{"role": role, "doi": "10.1234/test"} for role in roles],
        }
    )


@pytest.mark.parametrize(
    ("levels", "roles", "eligible"),
    [
        (["strain"], ["reference_doi", "bibliography_doi"], True),
        (["species"], ["reference_doi"], False),
        (["strain", "species"], ["reference_doi"], False),
        (["strain"], ["record_doi", "untyped_text"], False),
    ],
)
def test_rank_and_typed_key_are_independent(levels, roles, eligible):
    indices, matches = screen.owners([source(9, levels, roles)], {2})
    assert indices == {9}
    assert screen.qualifies(matches[2]) is eligible


def test_another_record_blocks_unique_match_even_at_a_different_rank():
    records = [source(9, ["strain"], ["reference_doi"]), source(11, ["species"], [])]
    assert not screen.qualifies(screen.owners(records, {2})[1][2])
    with pytest.raises(ValueError, match="index"):
        screen.owners([records[0], records[0]], {2})


def test_projection_gaps_require_original_raw_evidence(monkeypatch):
    monkeypatch.setattr(screen, "RAW_COUNT", 6)
    rows = [(i, {"General": {"BacDive-ID": i + 1}}) for i in range(6)]
    monkeypatch.setattr(screen, "iter_records", lambda path: iter(rows))
    assert len(screen.excluded_records(None, {1})) == 5
    rows[2][1]["General"]["NCBI tax id"] = [{"NCBI tax id": 17, "Matching level": "strain"}]
    with pytest.raises(ValueError, match="Unprojected record 2"):
        screen.excluded_records(None, {1})
