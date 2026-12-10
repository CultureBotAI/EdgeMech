"""Field and chronology regressions for the same-owner nonblind census, December 10, 2026."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_continuation_20261210 as continuation  # noqa: E402


@pytest.mark.parametrize("variant", ["genuine", "wrong_session", "failed", "replaced_text", "early_message"])
def test_refused_cli_never_borrows_a_resumed_final(variant):
    stream = [{"type": "thread.started", "thread_id": "original"}]
    for text in ("Initial message", "Refused"):
        stream.append({"type": "item.completed", "item": {"type": "agent_message", "text": text}})
    stream.append({"type": "turn.completed" if variant != "failed" else "turn.failed"})
    body = "\n".join(json.dumps(e) for e in stream).encode()
    session = "continuation" if variant == "wrong_session" else "original"
    text = {"replaced_text": "Accepted", "early_message": "Initial message"}.get(variant, "Refused") + "\n"
    if variant == "genuine":
        continuation.check_saved_cli_terminal(body, text.encode(), session)
    else:
        with pytest.raises(ValueError):
            continuation.check_saved_cli_terminal(body, text.encode(), session)


@pytest.mark.parametrize("variant", ["genuine", "swapped", "unrelated_label", "duplicate"])
def test_ordinary_issuance_requires_three_individually_labeled_controls(variant):
    controls = {"control/TASK-7-01.md": "a" * 64, "control/REGISTRATION-7-01.json": "b" * 64,
                "control/INPUTS.sha256": "c" * 64}
    task, registration, manifest = controls.values()
    if variant == "swapped":
        task, registration = registration, task
    label = "unrelated-task" if variant == "unrelated_label" else "task"
    issued = f"{label}{task}, registration{registration} and manifest{manifest}."
    if variant == "duplicate":
        issued += " and manifest" + manifest
    if variant == "genuine":
        continuation.check_received_controls(issued, controls, 7)
    else:
        with pytest.raises(ValueError):
            continuation.check_received_controls(issued, controls, 7)


@pytest.mark.parametrize("style", ["item", "record"])
@pytest.mark.parametrize("variant", ["genuine", "inverted", "wrong_date", "missing_start", "wrong_final",
                                     "swapped_startup_labels", "swapped_final_labels", "repeated_event"])
def test_source_read_comes_after_reopened_acceptance(style, variant):
    stamps = [f"2026-12-10T06:00:0{i}Z" for i in range(6)]
    a, b, c, d, e, f = [s.split("T")[1] for s in stamps]
    if style == "item":
        start = (f"received codex_tui.send_message_to_thread item at{a}; measured the actual clock{b}. "
                 f"matching digest returned at{c}. The saved ACCEPTANCE.json. "
                 f"Only afterward, call_ab12 at{d} began scientific reading")
        final = (f"literal acceptance, measured {b}, written/reopened/hash-read at {c}. "
                 f"First source-content read followed at {d}. COMPLETION records measured {e}; "
                 f"actual native task_complete is 2026-12-10T{f}.")
    else:
        start = (f"received codex_tui.send_message_to_thread record at{a}; actual date -u value{b}. "
                 f"Paired outputab12 at{c} returned0 and saved hash. "
                 f"The first own-source/rubric read followed at{d}, call_cd34.")
        final = (f"Literal ACCEPTANCE was measured{b} and written/reopened/hash-verified{c}, "
                 f"before first scientific-source call{d}. COMPLETION measured{e}; native task_complete{f}.")
    if variant == "inverted":
        stamps[2], stamps[3] = stamps[3], stamps[2]
    elif variant == "wrong_date":
        stamps[-1] = stamps[-1].replace("12-10", "12-11")
    elif variant == "missing_start":
        start = " ".join(stamps[:3])
    elif variant == "wrong_final":
        final = final.replace(f, "unavailable")
    elif variant == "swapped_startup_labels":
        start = start.replace(c, "placeholder").replace(d, c).replace("placeholder", d)
    elif variant == "swapped_final_labels":
        final = final.replace(c, "placeholder").replace(d, c).replace("placeholder", d)
    elif variant == "repeated_event":
        start = start + "\n" + start
    if variant == "genuine":
        continuation.check_observed_order(start, final, stamps)
    else:
        with pytest.raises(ValueError):
            continuation.check_observed_order(start, final, stamps)


@pytest.mark.parametrize("variant", ["genuine", "wrong_provider", "changed_comparator", "position_as_bool", "different_hash"])
def test_numbered_source_cells_authenticate_the_named_node_and_companion(variant):
    files = {"EDGE-HEADER.tsv": b"subject\tpredicate\tobject\n", "NODE-HEADER.tsv": b"id\tprovided_by\tsame_as\n",
             "released-original.tsv": b"S\tA\tO\n", "comparator-only-9.tsv": b"S\tB\tO\n",
             "released-subject.tsv": b"S\tx\t\n", "released-object.tsv": b"O\ta|b\tother\n"}
    pins = {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}
    reading = {}
    for role, name in (("target", "released-original.tsv"), ("subject", "released-subject.tsv"),
                       ("object", "released-object.tsv"), ("comparator", "comparator-only-9.tsv")):
        cells = files[name].rstrip(b"\n").split(b"\t")
        reading[role] = {"file": name + ":1", "bytes": len(files[name]), "columns": len(cells),
                         "populated": [i for i, c in enumerate(cells, 1) if c],
                         "blank": [i for i, c in enumerate(cells, 1) if not c]}
    reading["target"]["values_in_populated_order"] = ["S", "A", "O"]
    reading["subject"]["provider"] = "x"
    reading["object"].update(providers=["a", "b"], same_as="other")
    reading["comparator"].update(ordinal=9, role="context only", predicate="B", only_different_column=2)
    if variant == "wrong_provider":
        reading["object"]["providers"].reverse()
    elif variant == "changed_comparator":
        files["comparator-only-9.tsv"] = b"Z\tB\tO\n"
        pins["comparator-only-9.tsv"] = hashlib.sha256(files["comparator-only-9.tsv"]).hexdigest()
    elif variant == "position_as_bool":
        reading["subject"]["populated"][0] = True
    elif variant == "different_hash":
        pins["released-object.tsv"] = "f" * 64
    if variant == "genuine":
        target, members = continuation.source_projection(reading, pins, files, 10, 9)
        assert target == {"subject": "S", "predicate": "A", "object": "O"}
        assert members == set(files)
    else:
        with pytest.raises(ValueError):
            continuation.source_projection(reading, pins, files, 10, 9)
