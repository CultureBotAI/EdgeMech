import importlib
from pathlib import Path

import pytest


@pytest.fixture
def queue(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("cached_bacdive_shape_queue_20261210")


def example(doi, resolution="unique", role="reference_doi"):
    token = {"role": role, "normalized_doi": doi}
    entry = {"doi_occurrences": [token]}
    link = {"resolution": resolution, "entries": [entry]}
    return {"occurrence_id": "test", "row_sha256": "hash", "object": "shape",
            "matching_field_observations": [{"reference_links": [link]}]}


def test_cached_kind_and_host(queue):
    pdf = {"kind": "pdf", "size_bytes": 2}
    abstract = {"kind": "abstract", "size_bytes": 1}
    assert queue.bodies({"first": {"m1": [pdf], "m5": [abstract]},
                         "second": {"m1": [], "m5": [pdf, abstract]}}) == {"second": [pdf]}


@pytest.mark.parametrize("mode,role,qualifies", [("unique", "reference_doi", True),
                                                 ("ambiguous", "reference_doi", False),
                                                 ("unique", "record_doi", None)])
def test_reference_owner(queue, mode, role, qualifies):
    result = queue.case(example("original", mode, role), None, None, None, {"original": ["body"]})
    assert (None if result is None else result["qualifying"]) is qualifies


def test_compilation_roles_remain_distinct(queue):
    field = example(queue.COMPILER)
    original = dict(field, disposition="insufficient_independent_strain_identity",
                    compilation_row_candidates=[{"fields": {"article doi": "ARTICLE"}}],
                    raw_cross_references_by_compiler_owner={"parent": [{"state": "unique_target",
                        "targets": [{"doi_leads": [{"role": "reference_doi",
                                                    "normalized_doi": "article"}]}]}]})
    cache = {queue.COMPILER: ["body A"], "article": ["body B"]}
    held = queue.case(field, original, None, None, cache)
    assert not held["qualifying"]
    roles = {m["doi"]: m["routes"] for m in held["cached_papers"]}
    assert roles[queue.COMPILER] == ["compiler_itself"]
    assert roles["article"] == ["compiler_raw_cross_reference", "held_compiler_candidate"]
    added = queue.case(field, original, None, dict(field, doi="article"), cache)
    assert added["qualifying"]
    assert [m["doi"] for m in added["cached_papers"] if m["eligible_paper_lead"]] == ["article"]


def test_compiler_row_identity(queue):
    with pytest.raises(ValueError, match="identities differ"):
        queue.case(example("a"), dict(example("a"), row_sha256="other"), None, None, {})


def test_replay_rejects_unverified_pilot_before_source_access(queue, tmp_path, monkeypatch):
    pilot = tmp_path / "pilot"
    pilot.write_bytes(b"{}")
    pilot.chmod(0o600)
    output = tmp_path / "out"
    monkeypatch.setattr("sys.argv", ["queue", "--root", str(tmp_path), "--verified-canary",
                                    str(pilot), "--out", str(output)])
    with pytest.raises(ValueError, match="verified one-original"):
        queue.main()
    assert not output.exists()


def test_history_screen_checks_strain_identity(monkeypatch, queue):
    screen = importlib.import_module("screen_cached_shape_history_20261210")
    monkeypatch.setattr(screen, "screen_ids", lambda p: {"authored": set()})
    field = dict(example("a"), raw_record_indices=[0], bacdive_id=7, row_number=17)
    cases = {"cases": [{"field": field, "qualifying": True, "cached_papers": []}]}
    monkeypatch.setattr(screen, "iter_records", lambda source: [(0, {"General": {"BacDive-ID": 8}})])
    with pytest.raises(ValueError, match="strain identity differs"):
        screen.screen(None, None, cases)


def test_history_screen_rejects_forged_pilot(monkeypatch, tmp_path, queue):
    screen = importlib.import_module("screen_cached_shape_history_20261210")
    roster = tmp_path / "full"
    roster.write_bytes(b"verified")
    roster.chmod(0o600)
    monkeypatch.setattr(screen, "FULL", queue.digest(b"verified"))
    bad = tmp_path / "bad"
    bad.write_bytes(b"{}")
    bad.chmod(0o600)
    monkeypatch.setattr("sys.argv", ["screen", "--root", str(tmp_path), "--raw", "unused",
                                    "--queue", str(roster), "--verified-screen-canary", str(bad),
                                    "--out", str(tmp_path / "out")])
    with pytest.raises(ValueError, match="approved screening pilot"):
        screen.main()
