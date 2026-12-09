import gzip
import hashlib
import importlib
import json
from pathlib import Path

import pytest


def pin(root, name, value):
    if isinstance(value, str):
        value = value.encode()
    elif not isinstance(value, bytes):
        value = json.dumps(value).encode()
    (root / name).write_bytes(value)
    return {"path": name, "sha256": hashlib.sha256(value).hexdigest()}


@pytest.fixture
def append(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("append_nonblind_assessments_20261209")


def register(root, module, fault=None):
    identifier = "urn:kg-microbe:occurrence:v1:" + "a" * 64
    case = {"ordinal": 12, "occurrence_id": identifier}
    row_hash = "b" * 64
    states = {
        "strict_domain": "fails",
        "strict_range": "fails",
        "project_outcome": "accepted_under_house_rule",
    }
    model_row = {
        **case,
        **states,
        "row_sha256": row_hash,
        "relation": "RO:0002200",
        "object_curie": "METPO:1",
    }
    if fault == "model original":
        model_row["ordinal"] = 13
    model = pin(
        root,
        "audit.gz",
        gzip.compress(json.dumps({"model_version": "4.4.2", "rows": [model_row]}).encode()),
    )
    edge = {"ordinal": 12, "member": "merged-kg_edges.tsv", "copy": "RELEASE-ROW.tsv"}
    owner = {
        **case,
        "owner": "worker",
        "native_thread_id": "00000000-0000-0000-0000-000000000001",
        "native_turn_id": "00000000-0000-0000-0000-000000000002",
        "assignment": "Private nonblind six-axis assessment of one original using previously prepared sources",
        "dispatch_owner": "Root",
    }
    credits = dict.fromkeys(("scientific_workflow", "production", "calibration"), 0)
    owner.update({k + "_credit": v for k, v in credits.items()})
    whole = {"/case-12/RELEASE-ROW.tsv": row_hash, "/source/audit.gz": model["sha256"]}
    for i, key in enumerate(("reservation", "registration", "task")):
        owner[key] = f"/source/{key}.md"
        owner[key + "_sha256"] = str(i) * 64
        whole[owner[key]] = owner[key + "_sha256"]
    evidence = {
        "release": {"edge": edge},
        "model": {"audit_file": "/source/audit.gz", "row": "/rows/0", "audit_version": "4.4.2"},
    }
    cats = dict(
        claim="SUPPORTED_AS_STATED",
        literature="SUPPORTS",
        relation="CORRECT",
        subject="CORRECT",
        object="CORRECT",
        source_fidelity="SUPPORTED",
    )
    row = {
        **case,
        "axes": {
            k: {
                "category": v,
                "evidence": "observed",
                "limits": "this case",
                "locators": ["/evidence/release/edge"],
            }
            for k, v in cats.items()
        },
        "credits": credits,
        "evidence_index": "PINS-AND-LOCATORS.json",
        "owner": "worker",
        "original": {"object": "METPO:1", "relation": "RO:0002200", "member": edge["member"]},
        "blind_input": False,
        "canonical_save": False,
        "review_type": "private_nonblind_six_axis_assessment",
    }
    if fault == "credit":
        credits["production"] = False
    if fault == "successor":
        row["supersedes_sha256"] = "e" * 64
    if fault == "evidence":
        row["axes"]["relation"]["locators"] = ["/evidence/missing"]
    if fault == "qualified self":
        row["owner"] = owner["owner"] = "  /ROOT/WoRKer/  "
    if fault == "foreign owner":
        owner["origin"] = "M1"
    pins = case | {"evidence": evidence, "whole_files": whole}
    if fault == "foreign pins":
        pins["origin"] = "M1"
    src = pin(root, "ASSESSMENT.json", row)
    native = {
        "format": module.parallel.FORMAT,
        "owner_acceptance": pin(root, "OWNER-ACCEPTANCE.json", owner),
        "pins": pin(root, "PINS-AND-LOCATORS.json", pins),
        "report": pin(root, "REPORT.md", "case report"),
    }
    frozen = [src, native["owner_acceptance"], native["pins"], native["report"]]
    reopened = {
        ref["path"]: {"sha256": ref["sha256"], "bytes": (root / ref["path"]).stat().st_size}
        for ref in frozen
    }
    if fault == "writer sha":
        reopened["ASSESSMENT.json"]["sha256"] = "c" * 64
    writer = owner | {"worker_files_reopened": reopened}
    writer.pop("origin", None)
    if fault == "foreign writer":
        writer["origin"] = "M1"
    native["readback"] = pin(root, "READBACK.json", writer)
    final_actor = "worker" if fault in {"self", "qualified self"} else "different-reviewer"
    final = [
        f"Review clock:today. Reviewer:/root/{final_actor}. Scope: original12. PASS within that scope.",
        f"Full original identity {identifier.rsplit(':', 1)[-1]}, ordinal12,",
        f"Native UUID{owner['native_thread_id']}, turn{owner['native_turn_id']}.",
        f"task SHA{owner['task_sha256']} was independently matched",
    ]
    for ref in [*frozen, native["readback"]]:
        name = ref["path"]
        if not (fault == "missing readback" and name == "READBACK.json"):
            final.append(f"| {name} | {(root / name).stat().st_size} | {ref['sha256']} |")
    native.update(
        independent_review=pin(root, "FINAL.md", "\n\n".join(final)),
        model=model,
        model_outcomes=states,
    )
    if fault == "strict":
        native["model_outcomes"]["strict_range"] = "passes"
    return case | {
        "case_pointer": "",
        "supersedes_sha256": None,
        "role": "M5 independently accepted nonblind",
        "source": src,
        "native": native,
    }


def test_native_authored_category_and_model_bases(append, tmp_path):
    entry = register(tmp_path, append)
    row_sha, axes = append.source_decision(tmp_path, entry)
    assert row_sha == "b" * 64 and axes["relation"] == "CORRECT"
    ledger = {}
    append.apply_version(ledger, {}, entry, axes)
    version = ledger[12]["versions"][0]
    assert version["native"]["model_outcomes"] == {
        "strict_domain": "fails",
        "strict_range": "fails",
        "project_outcome": "accepted_under_house_rule",
    }
    assert version["assessment_role"] == "M5 independently accepted nonblind"


@pytest.mark.parametrize(
    "fault",
    [
        "model original",
        "credit",
        "successor",
        "evidence",
        "writer sha",
        "self",
        "qualified self",
        "foreign owner",
        "foreign writer",
        "foreign pins",
        "missing readback",
        "strict",
    ],
)
def test_independently_broken_native_proofs_refused(append, tmp_path, fault):
    entry = register(tmp_path, append, fault)
    with pytest.raises((ValueError, KeyError)):
        append.source_decision(tmp_path, entry)
