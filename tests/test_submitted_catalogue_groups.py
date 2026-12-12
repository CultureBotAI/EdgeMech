"""Control the dated ledger exclusion, transport scope and saved-pilot order (2026-12-12)."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_submitted_catalogue_groups_20261212 as check  # noqa: E402


def pinned(root, name, raw):
    path = root / name
    path.write_bytes(raw)
    return {"path": str(path), "sha256": check.sha(raw)}


def test_legacy_display_does_not_establish_case_acknowledgement(tmp_path):
    header = ["primary_knowledge_source", "predicate"]
    row = pinned(tmp_path, "row.tsv", b"source\tpredicate\n")
    n = 5
    occurrence = "urn:kg-microbe:occurrence:v1:" + "f" * 64
    physical = pinned(tmp_path, "physical.json", check.encoded({
        "eligible": True, "ordinal": n, "occurrence_id": occurrence, "row_sha256": row["sha256"],
    }))
    members = "".join(f'{pin["sha256"]}  {Path(pin["path"]).name}\n' for pin in (row, physical))
    seal = pinned(tmp_path, "seal", members.encode())
    request = "Review original 5"
    generic = pinned(tmp_path, "input", f'{request} {seal["sha256"]}\nQueued follow-up inputs'.encode())
    case = {"ordinal": n, "packet": seal, "release": "row.tsv", "identity": "physical.json",
            "intake": generic, "acknowledgement": generic, "request_excerpt": request}
    groups = {("source", "predicate"): {"source": "source", "predicate": "predicate",
              "authored": 0, "historical": 1, "eligible": 22}}
    exclusions = [set(), set(), set()]
    selected = check.case_row(case, header, exclusions, groups, {})
    assert selected["receipt_scope"] == "written_intake_with_generic_queue_display"
    thread = "00000000-0000-0000-0000-000000000001"
    case.update(queue_thread=thread,
                intake=pinned(tmp_path, "request.json", check.encoded({"thread": thread,
                              "intake": f'{request} {seal["sha256"]}'})),
                acknowledgement=pinned(tmp_path, "ack", f"Queued message {thread} for thread {thread}.".encode()))
    selected = check.case_row(case, header, exclusions, groups, {n: thread})
    assert selected["receipt_scope"] == "relay_observed_case_message_id_matched_to_queue_receipt"
    assert selected["relay_message_id"] == thread
    with pytest.raises(ValueError, match="Already present"):
        check.case_row(case, header, [set(), {occurrence}, set()], groups, {n: thread})
    case["acknowledgement"] = pinned(tmp_path, "swapped", f"Queued message {'a'*8}{thread[8:]} for thread {thread}.".encode())
    with pytest.raises(ValueError, match="attributed relay case"):
        check.case_row(case, header, exclusions, groups, {n: thread})
    case["acknowledgement"] = pinned(tmp_path, "wrong", b"Queued message 1 for thread other.")
    with pytest.raises(ValueError, match="thread"):
        check.case_row(case, header, exclusions, groups, {n: thread})


def test_full_requires_recomputed_pilot_before_opening_other_cases(tmp_path, monkeypatch):
    ledger = pinned(tmp_path, "ledger", b"4\turn\thash\thistorical\n")
    idx = "b" * 64
    sources = pinned(tmp_path, "group-inputs", f'{idx}  citation\n{ledger["sha256"]}  ledger\n'.encode())
    groups = pinned(tmp_path, "groups", check.encoded({"phase": "full", "census_sha256": idx, "groups": []}))
    spec = {"originals": 1, "census": ledger, "groups": groups, "group_inputs": sources,
            "public_relay": pinned(tmp_path, "relay.tsv", b"5\t00000000-0000-0000-0000-000000000001\n"),
            "group_ledger_member": "ledger", "group_index_member": "citation", "citation_index_sha256": idx,
            "release_header": pinned(tmp_path, "header", b"subject\tpredicate\n"), "cases": [5, 6]}
    pin = pinned(tmp_path, "selection", check.encoded(spec))
    args = SimpleNamespace(inputs=pin["path"], sha256=pin["sha256"], out=tmp_path, phase="pilot")
    selected = []

    def record(case, *_):
        selected.append(case)
        return {"ordinal": case}

    monkeypatch.setattr(check, "case_row", record)
    check.run(args)
    assert selected == [5]
    (tmp_path / "pilot.json").write_bytes(b"{}")
    args.phase = "full"
    with pytest.raises(ValueError, match="Saved pilot differs"):
        check.run(args)
    assert selected == [5, 5]
