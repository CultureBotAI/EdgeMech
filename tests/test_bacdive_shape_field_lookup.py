"""Exercise the #345/#406 ordinal lookup without exposing archived biological records."""

import copy
import json
import sys
from pathlib import Path

import pytest
from kg_microbe_curation.identity import occurrence_id

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import lookup_bacdive_shape_field_evidence_20261209 as lookup


@pytest.fixture
def archive(tmp_path, monkeypatch):
    sha = "1" * 64
    refs = [
        {
            "reference_id": "8",
            "raw_reference_id": 8,
            "resolution": "unique",
            "entries": [
                {
                    "reference_pointer": "/8/Reference/0",
                    "doi_occurrences": [
                        {"role": "reference_doi", "pointer": "/8/Reference/0/doi~1url"},
                        {"role": "record_doi", "pointer": "/8/Reference/0/doi~1url/1"},
                    ],
                }
            ],
        }
    ]
    obs = [
        {
            "owner_pointer": f"/8/field/{p}",
            "field_pointer": f"/8/field/{p}/value",
            "raw_shape": "same",
            "reference_links": copy.deepcopy(refs),
        }
        for p in (1, 2)
    ]
    rows = []
    for ordinal, fields, reason in [
        (1, obs, "shape_field_with_linked_bibliographic_doi"),
        (3, [], "no_exact_matching_shape_field"),
    ]:
        ident = occurrence_id(
            manifest_sha256=sha,
            member=lookup.MEMBER,
            member_sha256=sha,
            row_number=ordinal,
            row_sha256=sha,
        )
        rows.append(
            {
                "row_number": ordinal,
                "row_sha256": sha,
                "occurrence_id": ident,
                "matching_field_observations": fields,
                "disposition": reason,
            }
        )
    data = b"".join(json.dumps(r).encode() + b"\n" for r in rows)
    stream = tmp_path / "occurrences.jsonl"
    stream.write_bytes(data)
    monkeypatch.setattr(lookup, "ROWS", lookup.digest(data))
    summary = {
        k: sha
        for k in [
            "raw_sha256",
            "release_manifest_sha256",
            "producer_finalization_sha256",
            "scope_sha256",
            "metpo_sheet_sha256",
            "catalog_sha256",
            "catalog_verifier_sha256",
        ]
    }
    summary.update(ordinal=None, eligible=2, occurrence_jsonl_sha256=lookup.ROWS)
    s = lookup.encoded(summary)
    (tmp_path / "summary.json").write_bytes(s)
    monkeypatch.setattr(lookup, "SUMMARY", lookup.digest(s))
    build = {
        "phase": "full",
        "full_retained_member_pairs_rehashed": True,
        "scientific_before_after_maps_equal": True,
        "raw_file": {"sha256": sha},
        "release_manifest_sha256": sha,
        "release_members": {lookup.MEMBER: {"sha256": sha}},
        "admitted_bacdive_members": {
            k: {"sha256": sha} for k in ("source_finalization.json", "edges.tsv")
        },
        "archived_inputs": {
            f"attempt-5cenu5jq/raw-{time}.json": {"sha256": sha} for time in ("before", "after")
        },
        "raw_guard_sidecar_digests_embedded_in_transform_receipt": False,
        "operating_system_file_open_event_attested": False,
    }
    b = lookup.encoded(build)
    (tmp_path / "build.json").write_bytes(b)
    monkeypatch.setattr(lookup, "BUILD", lookup.digest(b))
    return tmp_path, rows, summary, build


def test_saved_field_owners_and_typed_leads_are_independent_per_lookup(archive):
    path, rows, _, _ = archive
    source = lookup.ShapeEvidence(path, path / "build.json")
    stream = path / "occurrences.jsonl"
    stream.write_bytes(b"changed after authentication")
    found = source.lookup(1, rows[0]["occurrence_id"])
    assert found["inventory_row"] == rows[0]
    assert found["inventory_row_sha256"] == lookup.digest(json.dumps(rows[0]).encode() + b"\n")
    obs = found["inventory_row"]["matching_field_observations"]
    assert [o["owner_pointer"] for o in obs] == ["/8/field/1", "/8/field/2"]
    assert all(
        found[k] == 0
        for k in ("scientific_review_credit", "calibration_credit", "production_credit")
    )
    obs[0]["reference_links"].clear()
    found["source_context"]["raw_sha256"] = "invented"
    assert source.lookup(1)["inventory_row"] == rows[0]
    assert source.lookup(1)["source_context"]["raw_sha256"] == "1" * 64
    assert source.lookup(3)["inventory_row"] == rows[1]
    for bad in (0, True, 1.0, 2, 4):
        with pytest.raises(ValueError):
            source.lookup(bad)
    with pytest.raises(ValueError, match="Different original"):
        source.lookup(1, rows[1]["occurrence_id"])
    with pytest.raises(ValueError, match="Digest mismatch"):
        lookup.ShapeEvidence(path, path / "build.json")


@pytest.mark.parametrize("filename", ["summary.json", "build.json"])
def test_substituted_summary_or_build_is_rejected(archive, filename):
    path, *_ = archive
    (path / filename).write_bytes(b"{}")
    with pytest.raises(ValueError, match="Digest mismatch"):
        lookup.ShapeEvidence(path, path / "build.json")


def test_crossed_snapshot_and_non_full_build_fail(archive):
    _, _, s, b = archive
    for mutated in [
        {**b, "raw_file": {"sha256": "2" * 64}},
        {**b, "phase": "canary"},
        {**b, "release_manifest_sha256": "2" * 64},
        {**b, "full_retained_member_pairs_rehashed": False},
    ]:
        with pytest.raises(ValueError):
            lookup.context(s, mutated)
    with pytest.raises(ValueError):
        lookup.context({**s, "producer_finalization_sha256": "2" * 64}, b)


def test_offset_cardinality_order_and_integer_identity():
    one = b'{"row_number":1}\n'
    for invalid in (one + one, b'{"row_number":1.0}\n', b'{"row_number":true}\n'):
        with pytest.raises(ValueError):
            lookup.offsets(invalid, 1)
    with pytest.raises(ValueError):
        lookup.offsets(one, 2)


def test_private_idempotent_publication(tmp_path):
    output = tmp_path / "private" / "proof.json"
    lookup.save_once(output, b"first")
    assert output.stat().st_mode & 0o777 == 0o600
    lookup.save_once(output, b"first")
    with pytest.raises(ValueError):
        lookup.save_once(output, b"replacement")
    assert output.read_bytes() == b"first"
    alias = output.parent / "alias.json"
    alias.symlink_to(output)
    with pytest.raises(ValueError):
        lookup.save_once(alias, b"first")


@pytest.mark.parametrize("mode", [0o640, 0o644])
def test_existing_matching_output_must_already_be_private(tmp_path, mode):
    path = tmp_path / "public.json"
    path.write_bytes(b"already here")
    path.chmod(mode)
    with pytest.raises(ValueError, match="private regular file"):
        lookup.save_once(path, b"already here")
    assert path.stat().st_mode & 0o777 == mode
    assert path.read_bytes() == b"already here"
