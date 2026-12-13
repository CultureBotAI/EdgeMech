"""Regressions for the prospective BacDive field/record matching certificate."""

import csv
import importlib
import itertools
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("match_field_witnesses_to_records_20261213")


@pytest.mark.parametrize("declared", ["nested/result.tsv", "./nested/result.tsv"])
def test_sealed_inputs_accepts_both_member_spellings(audit, tmp_path, declared):
    member = tmp_path / "nested" / "result.tsv"
    member.parent.mkdir()
    member.write_bytes(b"result\n")
    handoff = tmp_path / "HANDOFF.sha256"
    handoff.write_text(f"{audit.file_hash(member)}  {declared}\n")
    seal = audit.file_hash(handoff)
    read = audit.sealed_inputs(tmp_path, seal)
    for requested in ("nested/result.tsv", "./nested/result.tsv"):
        assert read(requested) == member

    member.write_bytes(b"modified\n")
    with pytest.raises(ValueError, match="Wrong input hash"):
        read("./nested/result.tsv")
    handoff.write_text(handoff.read_text() + "\n")
    with pytest.raises(ValueError, match="Wrong census manifest"):
        audit.sealed_inputs(tmp_path, seal)


@pytest.mark.parametrize("second_digest", ["a" * 64, "b" * 64])
def test_sealed_inputs_rejects_member_listed_with_two_spellings(audit, tmp_path, second_digest):
    handoff = tmp_path / "HANDOFF.sha256"
    handoff.write_text(f"{'a' * 64}  ./nested/result.tsv\n{second_digest}  nested/result.tsv\n")
    with pytest.raises(ValueError, match="Repeated manifest member"):
        audit.sealed_inputs(tmp_path, audit.file_hash(handoff))


@pytest.mark.parametrize("suffix", ["/", "/."])
def test_sealed_inputs_preserves_regular_file_requirement(audit, tmp_path, suffix):
    member = tmp_path / "result.tsv"
    member.write_bytes(b"result\n")
    digest = audit.file_hash(member)
    handoff = tmp_path / "HANDOFF.sha256"
    handoff.write_text(f"{digest}  ./result.tsv{suffix}\n")
    with pytest.raises(ValueError, match="Expected a file member"):
        audit.sealed_inputs(tmp_path, audit.file_hash(handoff))

    handoff.write_text(f"{digest}  result.tsv\n")
    read = audit.sealed_inputs(tmp_path, audit.file_hash(handoff))
    with pytest.raises(ValueError, match="Expected a file member"):
        read("./result.tsv" + suffix)


def test_matching_agrees_with_brute_force(audit):
    works, records = ("A", "B", "C"), (1, 2, 3)
    edges = list(itertools.product(works, records))
    for mask in range(1 << len(edges)):
        graph = {w: {} for w in works}
        for bit, (w, r) in enumerate(edges):
            if mask & (1 << bit):
                graph[w][r] = bit
        matches, left_cover, right_cover = audit.matching(graph)
        choices = itertools.product(*[(None, *graph[w]) for w in works])
        optimum = max(len(set(c) - {None}) for c in choices)
        assert len(matches) == len(set(matches.values())) == optimum
        assert all(r in graph[w] for w, r in matches.items())
        assert len(left_cover) + len(right_cover) == optimum
        assert all(w in left_cover or r in right_cover for w in works for r in graph[w])


def make_tsv(path, header, data):
    with path.open("w", newline="") as output:
        table = csv.writer(output, delimiter="\t", lineterminator="\n")
        table.writerow(header.split())
        table.writerows(data)
    return path


def test_source_only_baseline_and_unresolved_native_position(audit, tmp_path):
    record_rows = make_tsv(
        tmp_path / "records.tsv",
        "raw_index bacdive_id route representative_ordinal occurrence_id row_sha256 "
        "planned_field_ordinals literal pmid_with_doi pmid_unresolved title_item",
        [[0, 16, "planned_field_record", 19, "u19", "h19", "19", 1, 0, 1, 0]],
    )
    pending, recorded, rows, counts = audit.read_records(record_rows, {}, {19: ("u19", "h19")})
    assert pending == {16: (19, "u19", "h19")} and recorded == {19: 16}
    positions = make_tsv(
        tmp_path / "positions.tsv",
        "raw_index bacdive_id record_route representative_ordinal series doi source_role pointer",
        [
            [
                0,
                16,
                "planned_field_record",
                19,
                "literal",
                "doi-A",
                "reference_doi",
                "/0/Reference/2",
            ],
            [0, 16, "planned_field_record", 19, "pmid_item", "", "bibliography", "/0/External/0"],
        ],
    )
    numbered, n, works = audit.checked_source_positions(positions, rows, counts)
    assert numbered == {("/0/Reference/2", "doi-A"): 16} and (n, works) == (2, 1)
    with pytest.raises(ValueError, match="counts differ"):
        audit.checked_source_positions(positions, rows, {})
    with pytest.raises(ValueError, match="Unknown or repeated"):
        audit.read_records(record_rows, {}, {})


def test_ranked_candidate_requires_numbered_match_and_qualifying_identity(audit, tmp_path):
    path = make_tsv(
        tmp_path / "ranked.tsv",
        "doi ordinal occurrence_id row_sha256 numbered",
        [["doi-A", 7, "urn7", "hash7", '[["/0/Reference/2","105"]]']],
    )
    strict, ids, refs = {"doi-A": {7}}, {7: ("urn7", "hash7")}, {("/0/Reference/2", "doi-A"): 26}
    assert audit.ranked_records(path, strict, ids, refs) == {7: 26}
    with pytest.raises(KeyError):
        audit.ranked_records(path, strict, ids, {("/0/Reference/2", "doi-B"): 26})
    with pytest.raises(ValueError, match="qualifying physical field"):
        audit.ranked_records(path, {"doi-A": {8}}, ids, refs)


def test_documented_record_requires_correct_source_link(audit, tmp_path):
    path = make_tsv(
        tmp_path / "case-records.tsv",
        "ordinal occurrence_id row_sha256 bacdive_id",
        [[7, "urn7", "hash7", 10]],
    )
    census = {7: ("urn7", "hash7"), 8: ("urn8", "hash8")}
    bridge = {8: 11}
    good = {0: (10, "documented_record", 7), 1: (11, "documented_witness", 8)}
    audit.verify_documented_records(path, census, good, bridge)
    with pytest.raises(ValueError, match="no link to this record"):
        audit.verify_documented_records(path, census, {0: (11, "documented_record", 7)}, bridge)
    with pytest.raises(ValueError, match="no native record link"):
        audit.verify_documented_records(path, census, {0: (10, "documented_witness", 8)}, bridge)
    with pytest.raises(ValueError, match="already has a census link"):
        audit.verify_documented_records(path, census, {0: (10, "planned_field_record", 19)}, bridge)


def test_release_declaration_and_physical_digest(audit, tmp_path):
    from argparse import Namespace

    release = {"rows": 20, "sha256": "1" * 64}
    manifest = tmp_path / "release.json"
    manifest.write_text(audit.json.dumps({"members": {"edges.tsv": release}}))
    pin = audit.file_hash(manifest)
    digest = "2" * 64
    oid = audit.occurrence_id(
        manifest_sha256=pin,
        member="edges.tsv",
        member_sha256=release["sha256"],
        row_number=7,
        row_sha256=digest,
    )
    audit.verify_physical_triples(pin, "edges.tsv", release, {7: (oid, digest)})
    with pytest.raises(ValueError, match="Row digest"):
        audit.verify_physical_triples(pin, "edges.tsv", release, {7: (oid, "0" * 64)})
    bridge = tmp_path / "bridge.json"
    bridge.write_text(
        audit.json.dumps(
            {
                "release_manifest_sha256": "0" * 64,
                "edge_member_sha256": release["sha256"],
                "release_rows": 20,
            }
        )
    )
    args = Namespace(
        release_member="edges.tsv",
        release_manifest=manifest,
        release_sha256=pin,
        bridge_manifest=bridge,
        bridge_sha256=audit.file_hash(bridge),
    )
    with pytest.raises(ValueError, match="different release"):
        audit.read_bridge(args, {})
