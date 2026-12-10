"""Exercise source roster, identity and projection boundaries on a synthetic native wave."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_local_profile_20261210 as profile  # noqa: E402
from kg_microbe_curation.identity import occurrence_id  # noqa: E402


@pytest.fixture
def native(tmp_path):
    core, ordinal = profile.core, 17
    paths = tuple(Path("original") / name for name in
                  ("ASSESSMENT.json", "NATIVE-FINAL.md", "RELEASE-ROW.tsv", "INDEPENDENT.md"))
    (tmp_path / "original").mkdir()
    index = Path("wave-index.md")
    row = b"taxon\tpredicate\tobject\n"
    digest = core.sha(row)
    oid = occurrence_id(manifest_sha256=core.MANIFEST, member=core.MEMBER, member_sha256=core.MEMBER_SHA,
                        row_number=ordinal, row_sha256=digest)
    assessment = {"ordinal": ordinal, "occurrence_id": oid, "original_release_row_sha256": digest,
                  "axes": {k: next(iter(v)) for k, v in core.CATEGORIES.items()}}
    blobs = (json.dumps(assessment).encode(), b"native terminal", row, b"independent terminal")
    for path, data in zip(paths, blobs, strict=True):
        (tmp_path / path).write_bytes(data)
    (tmp_path / index).write_bytes(b"wave closure")
    def scope(n, digests, closure):
        assert n == ordinal and digests[paths[-1].name] == core.sha(blobs[-1]) and closure == b"wave closure"
        assert all(isinstance(digest, str) and len(digest) == 64 for digest in digests.values())
        return {"artifact_status": "PASS", "process_status": "LIMITED", "source_status": "HOLD",
                "outer_status": "EXIT_0", "scope_level": "UNRESOLVED", "source_extent": "UNKNOWN",
                "native_task_complete_utc": "2026-12-10T12:00:00Z"}, 0
    manifest = "".join(f"{core.sha(blob)}  {p.as_posix()}\n" for p, blob in zip(paths, blobs, strict=True))
    cfg = {"independent_final": paths[-1], "independent_sha256": core.sha(blobs[-1]), "closure": index,
           "closure_sha256": core.sha(b"wave closure"), "bundle_sha256": core.sha(manifest.encode()),
           "read_scope": scope}
    return tmp_path, ordinal, paths, cfg


def test_exact_roster_and_observer_project_only_existing_axes_and_status(native):
    root, n, paths, cfg = native
    row = profile.project_original(root, n, paths, **cfg)
    assert (row["ordinal"], row["source_status"], row["verified_file_count"]) == (n, "HOLD", 5)
    assert "wave closure" not in json.dumps(row)


def test_only_the_enrolled_author_pointer_supplies_categories(native):
    root, n, paths, cfg = native
    source = root / paths[0]
    assessment = json.loads(source.read_bytes())
    axes = assessment.pop("axes")
    assessment["decisions"] = {"recorded": axes}
    source.write_text(json.dumps(assessment))
    lines = "".join(f"{profile.core.sha((root / p).read_bytes())}  {p.as_posix()}\n" for p in paths)
    cfg["bundle_sha256"] = profile.core.sha(lines.encode())
    with pytest.raises(KeyError):
        profile.project_original(root, n, paths, **cfg)
    result = profile.project_original(root, n, paths, **cfg, axes_pointer="/decisions/recorded")
    assert result["categories"] == axes


@pytest.mark.parametrize("attack", ["reorder", "ambiguous", "index", "wrong_original", "unbound_source", "freeform_scope"])
def test_refuses_bad_enrollment_or_scope(native, attack):
    root, n, paths, cfg = native
    if attack == "reorder":
        paths = tuple(reversed(paths))
    elif attack == "ambiguous":
        paths += (Path("other") / paths[0].name,)
    elif attack == "index":
        (root / cfg["closure"]).write_bytes(b"replacement")
    elif attack == "wrong_original":
        n += 1
    elif attack == "unbound_source":
        (root / paths[1]).write_bytes(b"alternate terminal")
    else:
        cfg["read_scope"] = lambda *args: ({"private_text": "private"}, 0)
    with pytest.raises(ValueError):
        profile.project_original(root, n, paths, **cfg)
