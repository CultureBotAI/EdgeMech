"""Exercise planner Parquet pins and title/literal item provenance, #1599/#1601, 2026-12-13."""

import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import index_bacdive_work_occurrences_20261212 as index  # noqa: E402
from index_bacdive_position_inputs_20261213 import position_roles  # noqa: E402


@pytest.fixture
def planner_inputs(tmp_path, monkeypatch):
    root = tmp_path / "evidence"
    root.mkdir()

    def save(relative, blob):
        path = root / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(blob)
        return hashlib.sha256(blob).hexdigest()

    def manifest(name, fields):
        filename = f"{name.lower()}.json"
        pin = save(filename, json.dumps(fields).encode())
        monkeypatch.setattr(index, name, (filename, pin))
        return pin

    bridge = save("bridge-full/locators.parquet", b"bridge")
    bridge_manifest = manifest("BRIDGE", {"sha256": bridge, "counts": {
        "multiple_strain_rows": 0, "matched_rows": 2}})
    scope = manifest("ELIGIBLE", {"bridge_sha256": bridge, "graph_occurrences": {
        "excluded": {"any_explicit_locator": 0}, "eligible": {"any_explicit_locator": 2}}})
    declarations = {}
    literal = {"eligibility_join_sha256": scope, "locator_bridge_manifest_sha256": bridge_manifest,
               "locator_bridge_sha256": bridge}
    for member in ("mentions", "witnesses"):
        # Same basename exercises two legitimate, relocated copies without snapshot collisions.
        path = f"declarations/{member}/payload.parquet"
        digest = save(path, member.encode())
        literal[member] = {"sha256": digest}
        declarations[member] = {"path": path, "sha256": digest}
    manifest("LITERAL", literal)
    run_dir = tmp_path / "verified"
    run_dir.mkdir()
    return root, run_dir, declarations


def test_producer_consumes_both_declared_relocated_files(planner_inputs):
    root, run_dir, declarations = planner_inputs
    mentions, witnesses, bridge, _ = index.sources(root, run_dir, declarations)
    assert [Path(p).read_bytes() for p in (mentions, witnesses, bridge)] == [
        b"mentions", b"witnesses", b"bridge"]


@pytest.mark.parametrize("member", ["mentions", "witnesses"])
@pytest.mark.parametrize("failure", ["changed_pin", "wrong_bytes", "missing", "outside_root"])
def test_producer_rejects_unbound_parquet(planner_inputs, member, failure):
    root, run_dir, declarations = planner_inputs
    spec = declarations[member]
    if failure == "changed_pin":
        spec["sha256"] = "0" * 64
        error, message = ValueError, "differs from the frozen manifest"
    elif failure == "wrong_bytes":
        spec["path"] = "other.parquet"
        (root / spec["path"]).write_bytes(b"wrong")
        error, message = ValueError, "Different retained parquet"
    elif failure == "missing":
        spec["path"] = "missing.parquet"
        error, message = FileNotFoundError, "missing.parquet"
    else:
        outside = run_dir / "outside.parquet"
        outside.write_bytes(member.encode())
        (root / "escape.parquet").symlink_to(outside)
        spec["path"] = "escape.parquet"
        error, message = ValueError, "outside the evidence root"
    with pytest.raises(error, match=message):
        index.sources(root, run_dir, declarations)


def test_numbered_title_cannot_reuse_other_works_literal_item(tmp_path):
    mentions = tmp_path / "mentions.parquet"
    pq.write_table(pa.table({
        "reference_pointer": ["/8/Reference/4"], "normalized_doi": ["10.1/literal"],
    }), mentions)
    title = {"doi": "10.1/title", "numbered_title_items": "1",
             "numbered_title_pointer": "/7/Reference/4", "numbered_title_attributed_pmid": "27",
             "v11_pmid_only_numbered_reference_items": "0", "v11_pmid_only_bibliography_items": "0"}
    assert position_roles([title], [], [], mentions=mentions) == (
        ["10.1/title"], {"/7": {("10.1/title", "record_numbered_title")}})
    title["numbered_title_pointer"] = "/8/Reference/4"
    with pytest.raises(ValueError, match="already has a native literal DOI"):
        position_roles([title], [], [], mentions=mentions)
