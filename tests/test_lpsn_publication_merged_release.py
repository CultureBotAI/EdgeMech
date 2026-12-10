"""Exercise merged LPSN release direction, multiplicities and authenticated archives (#656)."""
import gzip
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verify_lpsn_publication_release_20261210 as audit  # noqa: E402

P = "doi:10.1000/example"
T = "lpsn:1"
HEADER = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tknowledge_level\n"
CONFIG = json.dumps({"merged_graph": {"source": dict.fromkeys(sorted(audit.STANDARD_SOURCES), {})}}).encode()
MARKER = " ".join(key + "=" + "a" * 20 for key in ("code", "shared", "data", "upstream", "schema"))
PROFILE = {"source_profile": {"qualified": True}}
ORIGINAL = {"ordinal": audit.PILOT, "taxon": T, "publication": P,
            "row_sha256": "1" * 64, "occurrence_id": "example"}


def edge(s, claim, o):
    pred, rel, src = claim
    return "\t".join((s, pred, o, rel, src, "knowledge_assertion")).encode() + b"\n"


def test_both_missing_and_unique_replacement_have_separate_multiplicities():
    old = edge(T, audit.OLD, P)
    new = edge(P, audit.MENTIONS, T)
    extra_source = edge(P, (*audit.MENTIONS[:2], "infores:other"), T)
    wrong_relation = edge(T, (audit.OLD[0], "wrong", audit.OLD[2]), P)
    wrong_direction = edge(T, audit.MENTIONS, P)
    groups = ([old, old, new, extra_source, wrong_relation, wrong_direction], [new], [new, new], [], [old])
    expected = (("both", 2, 1, 3), ("corrected_only", 0, 1, 0), ("corrected_only", 0, 2, 0),
                ("missing_both", 0, 0, 0), ("historical_only", 1, 0, 0))
    for rows, (state, h, c, n_other) in zip(groups, expected, strict=True):
        raw = HEADER + b"".join(rows)
        member, matches = audit.edge_member(io.BytesIO(raw), [ORIGINAL])
        result = audit.report([ORIGINAL], PROFILE, matches, "full")
        r, = result["originals"]
        assert member == {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "rows": len(rows)}
        assert (r["state"], r["historical"], r["corrected"], r["other"]) == (state, h, c, n_other)
        assert result["summary"]["all_selected_pairs_exactly_replaced"] == (h == 0 and c == 1)
        assert [v["row_sha256"] for v in r["witnesses"]] == [hashlib.sha256(line).hexdigest() for line in rows]
        assert [v["row_number"] for v in r["witnesses"]] == list(range(1, len(rows) + 1))


@pytest.mark.parametrize("residual", [edge(T, (audit.OLD[0], "", audit.OLD[2]), P),
                                      edge(T, (audit.OLD[0], "other", audit.OLD[2]), P),
                                      edge(P, audit.OLD, T)])
def test_close_match_in_either_direction_blocks_even_with_one_corrected_row(residual):
    _, matches = audit.edge_member(io.BytesIO(HEADER + edge(P, audit.MENTIONS, T) + residual), [ORIGINAL])
    summary = audit.report([ORIGINAL], PROFILE, matches, "full")["summary"]
    assert summary["corrected_rows"] == 1 and summary["historical_rows"] == 0
    assert summary["noncanonical_lpsn_close_match_rows"] == 1 and not summary["complete_release_accepted"]


def test_distinct_legitimate_assertion_and_another_source_do_not_block_lpsn_replacement():
    rows = [edge(P, audit.MENTIONS, T), edge(T, ("biolink:related_to", "rdfs:seeAlso", audit.OLD[2]), P),
            edge(T, (audit.OLD[0], "skos:closeMatch", "infores:other"), P)]
    _, matches = audit.edge_member(io.BytesIO(HEADER + b"".join(rows)), [ORIGINAL])
    summary = audit.report([ORIGINAL], PROFILE, matches, "full")["summary"]
    assert summary["other_endpoint_rows"] == 2 and summary["complete_release_accepted"]


def provenance(config=CONFIG):
    return {"commit": "test", "generated_at": "2026-01-01T00:00:00Z",
            "merge_config": {"name": "merge.yaml", "sha256": hashlib.sha256(config).hexdigest()},
            "source_finalization": {"required": True, "diagnostic_opt_out": False},
            "configured_source_markers": dict.fromkeys(audit.STANDARD_SOURCES, MARKER)}


@pytest.mark.parametrize("case", ["lpsn_only", "missing_marker", "explicitly_missing", "diagnostic", "additional_source"])
def test_source_scope_gates_correct_pairs(case):
    sources = {"lpsn_api": {}} if case == "lpsn_only" else json.loads(CONFIG)["merged_graph"]["source"]
    if case == "additional_source":
        sources["new_source"] = {}
    config = json.dumps({"merged_graph": {"source": sources}}).encode()
    prov = provenance(config)
    if case == "missing_marker":
        del prov["configured_source_markers"]["bacdive"]
    if case == "explicitly_missing":
        prov["configured_source_markers"]["bacdive"] = "no marker in data/transformed/bacdive"
    if case == "diagnostic":
        prov["source_finalization"]["diagnostic_opt_out"] = True
    if case == "additional_source":
        prov["configured_source_markers"]["new_source"] = MARKER
    release = {"source_profile": audit.complete_source_profile(prov, config)}
    release["source_profile"]["qualified"] = release["source_profile"]["configuration_and_markers_match"]
    _, hits = audit.edge_member(io.BytesIO(HEADER + edge(P, audit.MENTIONS, T)), [ORIGINAL])
    summary = audit.report([ORIGINAL], release, hits, "full")["summary"]
    assert summary["all_selected_pairs_exactly_replaced"]
    assert summary["complete_release_accepted"] == (case == "additional_source")
    with pytest.raises(ValueError, match="merge configuration differs"):
        audit.complete_source_profile(prov, b"different")


def test_participation_requires_separately_bound_evidence_even_with_all_markers(tmp_path):
    profile = audit.complete_source_profile(provenance(), CONFIG)
    release = {"archive_sha256": "1" * 64, "manifest_sha256": "2" * 64, "source_profile": profile}
    audit.qualify_build(release, None, None, None)
    assert profile["configuration_and_markers_match"] and not profile["qualified"]
    proof = tmp_path / "native-record"
    proof.write_bytes(b"synthetic test build evidence")
    data = {"format": "edgemech-reviewed-kg-build-scope/v1", "archive_sha256": release["archive_sha256"],
            "manifest_sha256": release["manifest_sha256"], "merge_config_sha256": profile["config_sha256"],
            "reviewed_execution_scope": "all_configured_sources", "actual_participating_sources": ["lpsn_api"],
            "upstream_evidence_sha256": hashlib.sha256(proof.read_bytes()).hexdigest()}
    path = tmp_path / "scope"
    for sources, expected in [(["lpsn_api"], False), (sorted(audit.STANDARD_SOURCES), True)]:
        data["actual_participating_sources"] = sources
        path.write_text(json.dumps(data))
        pin = hashlib.sha256(path.read_bytes()).hexdigest()
        audit.qualify_build(release, path, pin, proof)
        assert profile["qualified"] is expected
    with pytest.raises(ValueError):
        audit.qualify_build({**release, "archive_sha256": "e" * 64}, path, pin, proof)
    proof.write_bytes(b"different underlying evidence")
    with pytest.raises(ValueError, match="Digest mismatch"):
        audit.qualify_build(release, path, pin, proof)


def fixture_archive(path, *, repeated=False, node_hash=None):
    edges = HEADER + edge(T, audit.OLD, P)
    nodes = b"id\tcategory\tname\n" + b"lpsn:1\tbiolink:OrganismTaxon\tTest taxon\n"
    source = {audit.EDGES: edges, audit.NODES: nodes}
    members = {k: {"sha256": hashlib.sha256(v).hexdigest(), "bytes": len(v), "rows": 1} for k, v in source.items()}
    if node_hash:
        members[audit.NODES]["sha256"] = node_hash
    meta = {"manifest_version": 1, "members": members,
            "provenance": provenance()}
    manifest = json.dumps(meta).encode()
    with tarfile.open(path, "w:gz") as archive:
        entries = list(source.items()) + [(audit.MANIFEST, manifest)]
        if repeated:
            entries.append((audit.EDGES, edges))
        for name, content in entries:
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return hashlib.sha256(path.read_bytes()).hexdigest(), hashlib.sha256(manifest).hexdigest()


@pytest.mark.parametrize("variant", ["wrong_archive", "wrong_manifest", "wrong_node", "duplicate", "complete"])
def test_complete_archive_and_member_binding(tmp_path, variant):
    path = tmp_path / "release.tar.gz"
    arc, manifest = fixture_archive(path, repeated=variant == "duplicate",
                                    node_hash="f" * 64 if variant == "wrong_node" else None)
    if variant == "complete":
        release, rows = audit.archive_projection(path, arc, manifest, [ORIGINAL], CONFIG)
        assert release["commit"] == "test" and rows[audit.PILOT][0]["role"] == "historical"
    else:
        with pytest.raises(ValueError):
            audit.archive_projection(path, "e" * 64 if variant == "wrong_archive" else arc,
                                     "e" * 64 if variant == "wrong_manifest" else manifest, [ORIGINAL], CONFIG)


def test_canary_must_reproduce_witness_and_counts_on_the_same_release(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    path = tmp_path / "release.tar.gz"
    arc, manifest = fixture_archive(path)
    monkeypatch.setattr(audit, "population", lambda _: [ORIGINAL])
    args = SimpleNamespace(phase="one", roster=None, archive=path, archive_sha256=arc,
                           manifest_sha256=manifest, out=tmp_path / "one.gz", require_corrected=False,
                           merge_config=tmp_path / "merge.yaml", build_scope=None,
                           build_scope_sha256=None, build_scope_evidence=None)
    args.merge_config.write_bytes(CONFIG)
    assert audit.run(args) == 0
    pilot = json.loads(gzip.decompress(args.out.read_bytes()))
    args.phase, args.canary, args.out = "full", args.out, tmp_path / "full.gz"
    args.require_corrected, args.canary_sha256 = True, hashlib.sha256(args.canary.read_bytes()).hexdigest()
    assert audit.run(args) == 1
    assert args.out.is_file()
    pilot["originals"][0]["witnesses"][0]["row_number"] += 1
    args.canary.write_bytes(gzip.compress(json.dumps(pilot).encode()))
    args.canary_sha256, args.out = hashlib.sha256(args.canary.read_bytes()).hexdigest(), tmp_path / "forged.gz"
    with pytest.raises(ValueError, match="Entire pilot differs"):
        audit.run(args)
    assert not args.out.exists()
