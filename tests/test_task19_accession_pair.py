"""Check the two different Task19 terminal formats and their accepted predecessor."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import task19_accession_pair_20261210 as pair  # noqa: E402


@pytest.mark.parametrize("ordinal", pair.CASES)
@pytest.mark.parametrize("change", ["member_digest", "literature_category"])
def test_each_case_checks_the_signed_completion_and_verbatim_readback(ordinal, change):
    data = {name: name.encode() for name in pair.OUTPUTS.values()}
    refs = {name: {"sha256": pair.core.sha(blob)} for name, blob in data.items()}
    axes = dict.fromkeys(pair.core.CATEGORIES, "test category")
    if ordinal == 3401982:
        end = {
            label: {"file": name, "bytes": len(data[name]), **refs[name]}
            for label, name in pair.OUTPUTS.items()
        }
        checks = [
            {"member": True, "path": f"axes.{k}.category", "value": v} for k, v in axes.items()
        ]
        readback = {"checks": {"category_path_checks": checks}}
    else:
        end = {"output_sha256": {name: ref["sha256"] for name, ref in refs.items()}}
        readback = {
            "status": "verified",
            "verification_failures": [],
            "axes": {k: {"category": v} for k, v in axes.items()},
        }
    pair.terminal(ordinal, end, readback, data, refs, axes)
    if change == "member_digest":
        refs["ASSESSMENT.json"]["sha256"] = "0" * 64
    else:
        axes["literature"] = "changed verdict"
    with pytest.raises(ValueError):
        pair.terminal(ordinal, end, readback, data, refs, axes)


def test_missing_last_accepted_task19_original_rejected_before_accessing_inputs():
    directory = (
        Path(__file__).resolve().parents[1] / "docs/reviews/nonblind-census-manifests-20261209"
    )
    stale = directory / "17-task19-three-followons.json"
    with pytest.raises(ValueError, match="complete #545 predecessor"):
        pair.prior.manifest(
            Path("unused"),
            stale,
            [3401982],
            resolve=pair.bundle,
            expected=pair.PREVIOUS_MANIFEST,
            native_format=pair.FORMAT,
        )
    for name in ("18-task19-lmg-v02.json", "19-task19-cect-3401982.json"):
        pair.prior.require_task18_predecessor(
            directory, (directory / name).read_bytes(), pair.PREVIOUS_MANIFEST
        )


def test_predecessor_occurrence_and_versions_cannot_mask_a_different_physical_row(monkeypatch):
    old = {"ordinal": 22, "occurrence_id": "source", "versions": [{}], "row_sha256": "old-row"}
    monkeypatch.setattr(pair.core, "pinned", lambda *args: json.dumps({"rows": [old]}).encode())
    with pytest.raises(ValueError, match="prior sparse decision"):
        pair.summarize(
            Path("unused"),
            [({"sha256": pair.PREVIOUS_MANIFEST}, [])],
            {22: old},
            {22: "another-row"},
            {3401982},
        )


@pytest.mark.parametrize(
    ("ordinal", "identifier", "expected_authored"),
    [(200, "new decision", 88), (83, "old-83", 87), (83, "wrong ID", None), (200, "old-83", None)],
)
def test_future_appends_extend_the_frozen_authored_union_by_identity(
    monkeypatch, tmp_path, ordinal, identifier, expected_authored
):
    roster = [
        {
            "ordinal": n,
            "occurrence_id": f"old-{n}",
            "tier": "versioned_common" if n < 73 else "native_only",
        }
        for n in range(85)
    ]
    combined = {r["ordinal"]: r for r in roster[:73]}
    combined.update({n: {"occurrence_id": f"pair-{n}"} for n in pair.CASES})
    combined[ordinal] = {"occurrence_id": identifier}
    historical = {1: "old-1", 150: "historical-only"}
    inputs = {
        tmp_path / pair.PREVIOUS: json.dumps({"rows": []}).encode(),
        tmp_path / pair.ROSTER: json.dumps({"rows": roster}).encode(),
        tmp_path / pair.core.FROZEN: b"unrelated-frozen-id\n",
    }
    monkeypatch.setattr(pair.core, "pinned", lambda path, _sha: inputs[path])
    monkeypatch.setattr(pair.core, "historical_pairs", lambda root: historical)
    args = (tmp_path, [({"sha256": pair.PREVIOUS_MANIFEST}, [])], combined, {}, set(pair.CASES))
    if expected_authored is None:
        with pytest.raises(ValueError, match="authored ordinal or occurrence ID"):
            pair.summarize(*args)
    else:
        result = pair.summarize(*args)
        assert result["distinct_current_authored"] == expected_authored
        assert result["current_authored_or_historical"] == expected_authored + 1
        assert result["new_additional_task19_originals"] == 2
