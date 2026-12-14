import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def append(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("append_nonblind_assessments_20261209")


def stored(root, name, payload):
    data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
    (root / name).write_bytes(data)
    return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}


def entry(root):
    axes = dict(
        claim="SUPPORTED_AS_STATED",
        literature="SUPPORTS",
        relation="INCORRECT",
        subject_node="CORRECT",
        object_node="CORRECT",
        source_fidelity="SUPPORTED",
    )
    row = {
        "ordinal": 12,
        "occurrence_id": "urn:kg-microbe:occurrence:v1:" + "a" * 64,
        "row_sha256": "d" * 64,
        "origin": "M1",
        "author": "original assessor",
        "review_mode": "individual nonblind assessment",
        "formal_scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
        "axes": {k: {"category": v, "finding": "authored result"} for k, v in axes.items()},
    }
    descriptor = {k: row[k] for k in ("ordinal", "occurrence_id")}
    descriptor.update(
        role="M1 authored nonblind",
        source=stored(root, "case.json", {"item": row}),
        case_pointer="/item",
        supersedes_sha256=None,
    )
    return descriptor, row, axes


def test_chain_preserves_order_and_exact_ancestor(append, tmp_path):
    doc = {
        "format": append.FORMAT,
        "anchor_sha256": append.ANCHOR_SHA,
        "previous": None,
        "entries": [1],
    }
    first = stored(tmp_path, "one.json", doc)
    second = stored(tmp_path, "two.json", doc | {"previous": first, "entries": [2]})
    assert append.manifest_chain(tmp_path / "two.json", second["sha256"], first["sha256"]) == [
        (first, [1]),
        (second, [2]),
    ]
    with pytest.raises(ValueError, match="forks"):
        append.manifest_chain(tmp_path / "two.json", second["sha256"], append.ANCHOR_SHA)
    (tmp_path / "one.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed input"):
        append.manifest_chain(tmp_path / "two.json", second["sha256"], first["sha256"])


@pytest.mark.parametrize(
    "change", ["ordinal", "sha", "role", "blind", "axes", "credit", "source_predecessor"]
)
def test_invalid_authored_decision_refused(append, tmp_path, change):
    descriptor, row, _ = entry(tmp_path)
    if change == "ordinal":
        descriptor["ordinal"] += 1
    elif change == "sha":
        descriptor["source"]["sha256"] = "0" * 64
    elif change == "role":
        descriptor["role"] = "M5 independently accepted nonblind"
    elif change == "source_predecessor":
        descriptor["supersedes_sha256"] = "b" * 64
    else:
        if change == "blind":
            row["review_mode"] = "blind assessment"
        elif change == "axes":
            row["axes"]["literature"]["finding"] = ""
        else:
            row["production_credit"] = True
        descriptor["source"] = stored(tmp_path, "bad.json", {"item": row})
    with pytest.raises(ValueError):
        append.source_decision(tmp_path, descriptor)


def test_supersession_counts_one_original_and_preserves_both_sources(append, tmp_path):
    descriptor, row, axes = entry(tmp_path)
    assert append.source_decision(tmp_path, descriptor) == (row["row_sha256"], axes)
    ledger = {}
    append.apply_version(ledger, {}, descriptor, axes)
    before = ledger[12]["versions"][0].copy()
    with pytest.raises(ValueError, match="current version"):
        append.apply_version(ledger, {}, descriptor, axes)
    row["supersedes_sha256"] = before["sha256"]
    row["axes"]["literature"]["category"] = "PARTIAL"
    revised = descriptor | {
        "supersedes_sha256": before["sha256"],
        "source": stored(tmp_path, "new.json", {"item": row}),
    }
    _, new_axes = append.source_decision(tmp_path, revised)
    append.apply_version(ledger, {}, revised, new_axes)
    assert len(ledger) == 1 and len(ledger[12]["versions"]) == 2
    assert ledger[12]["versions"][0] == before
    assert ledger[12]["versions"][1]["categories"]["literature"] == "PARTIAL"


def test_uncounted_source_predecessor_does_not_get_an_extra_vote(append, tmp_path):
    descriptor, row, axes = entry(tmp_path)
    older = descriptor["source"]
    row["predecessor_sha256"] = older["sha256"]
    descriptor.update(source=stored(tmp_path, "new.json", {"item": row}), source_predecessor=older)
    _, result = append.source_decision(tmp_path, descriptor)
    assert result == axes
    ledger = {}
    append.apply_version(ledger, {}, descriptor, result)
    assert len(ledger[12]["versions"]) == 1
    assert ledger[12]["versions"][0]["source_predecessor"] == older
    wrong = descriptor | {"source_predecessor": descriptor["source"]}
    with pytest.raises(ValueError, match="source predecessor"):
        append.source_decision(tmp_path, wrong)


def test_independent_m1_proof_requires_same_original_and_exact_source(append, tmp_path):
    descriptor, row, axes = entry(tmp_path)
    descriptor["role"] = "M1 independently accepted nonblind"
    approval = {
        "format": "edgemech-independent-nonblind-acceptance/v1",
        "verdict": "PASS",
        "role": descriptor["role"],
        "ordinal": 12,
        "occurrence_id": row["occurrence_id"],
        "assessment_sha256": descriptor["source"]["sha256"],
        "independent_reviewer": "second reviewer",
    }
    descriptor["independent_readback"] = stored(tmp_path, "approval.json", approval)
    assert append.source_decision(tmp_path, descriptor)[1] == axes
    descriptor["independent_readback"] = stored(
        tmp_path, "self.json", approval | {"independent_reviewer": "  ORIGINAL   ASSESSOR  "}
    )
    with pytest.raises(ValueError, match="distinct from its source author"):
        append.source_decision(tmp_path, descriptor)
    descriptor["independent_readback"] = stored(tmp_path, "other.json", approval | {"ordinal": 13})
    with pytest.raises(ValueError, match="structured approval"):
        append.source_decision(tmp_path, descriptor)


@pytest.mark.parametrize(
    "error",
    [
        "wrong_scope",
        "wrong_row",
        "other_paragraph",
        "missing_hash",
        "pending",
        "foreign_assessment",
        "foreign_receipt",
        "different_writer",
        "self_review",
    ],
)
def test_pending_or_unrelated_checkpoint_cannot_approve_case(append, tmp_path, error):
    descriptor, row, _ = entry(tmp_path)
    row.update(origin="M5", blind_input=False, canonical_save=False, owner="worker")
    if error == "foreign_assessment":
        row["origin"] = "M1"
    row["axes"] = {
        k.replace("_node", ""): {
            "category": v["category"],
            "assessment": "observed",
            "evidence": "file",
        }
        for k, v in row["axes"].items()
    }
    source = stored(tmp_path, "native.json", row)
    receipt = stored(
        tmp_path,
        "readback.json",
        {
            "original_ordinal": 12,
            "occurrence_id": row["occurrence_id"],
            "owner": "other worker" if error == "different_writer" else "worker",
            "origin": "M1" if error == "foreign_receipt" else "M5",
            "blind_input": False,
            "canonical_save": False,
            "credits": {"formal_scientific": 0, "calibration": 0, "production": 0},
            "artifacts": {
                "ASSESSMENT.json": {
                    "bytes": (tmp_path / "native.json").stat().st_size,
                    "sha256": source["sha256"],
                }
            },
        },
    )
    review = "b" * 64
    result = f"{review} passed the six axes/source/model/readback scope."
    text = f"original12; {result} assessment{source['sha256']} readback{receipt['sha256']}."
    descriptor.update(
        source=source,
        case_pointer="",
        role="M5 independently accepted nonblind",
        native={
            "readback": receipt,
            "approval": stored(tmp_path, "ok.md", text),
            "review_sha256": review,
        },
    )
    if error in {"foreign_assessment", "foreign_receipt", "different_writer"}:
        with pytest.raises(ValueError, match="origin|identity or role"):
            append.source_decision(tmp_path, descriptor)
        return
    assert append.source_decision(tmp_path, descriptor)[0] == row["row_sha256"]
    if error == "self_review":
        proof = {
            "format": "edgemech-independent-nonblind-acceptance/v1",
            "ordinal": 12,
            "occurrence_id": row["occurrence_id"],
            "verdict": "PASS",
            "role": descriptor["role"],
            "readback_sha256": receipt["sha256"],
            "independent_review_sha256": review,
            "assessment_sha256": source["sha256"],
            "independent_reviewer": "second reviewer",
        }
        descriptor["native"]["approval"] = stored(tmp_path, "independent.json", proof)
        assert append.source_decision(tmp_path, descriptor)[0] == row["row_sha256"]
        descriptor["native"]["approval"] = stored(
            tmp_path, "self.json", proof | {"independent_reviewer": " WORKER "}
        )
        with pytest.raises(ValueError, match="distinct from its source author"):
            append.source_decision(tmp_path, descriptor)
        return
    if error == "wrong_scope":
        text = text.replace("six axes/source/model/readback", "source acquisition")
    elif error == "wrong_row":
        text = text.replace("original12", "original123")
    elif error == "other_paragraph":
        text = text.replace(" assessment", "\n\nassessment")
    elif error == "missing_hash":
        text = text.replace(receipt["sha256"], "0" * 64)
    else:
        text = text.replace("passed", "pending")
    descriptor["native"]["approval"] = stored(tmp_path, "bad.md", text)
    with pytest.raises(ValueError, match="independent M5 pass"):
        append.source_decision(tmp_path, descriptor)
