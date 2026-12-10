"""Test final Task51 finite command accounting and original control selection for #649."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_task51_last_20261210 as profile  # noqa: E402


def stream(commands):
    records = [{"type": "thread.started", "thread_id": "synthetic"}]
    for ident, code, status in commands:
        records.append({"type": "item.completed", "item": {
            "id": ident, "type": "command_execution", "exit_code": code, "status": status,
        }})
    return "\n".join(json.dumps(r) for r in records).encode()


def test_inventory_retains_recovered_command_failures():
    assert profile.completed_commands(stream([("a", 0, "completed"), ("b", 2, "failed")])) == ("synthetic", {0: 1, 2: 1})


@pytest.mark.parametrize("extra", [("a", 0, "completed"), ("b", 2, "completed"), ("c", True, "failed")])
def test_rejects_repeated_or_conflicting_command_results(extra):
    with pytest.raises(ValueError):
        profile.completed_commands(stream([("a", 0, "completed"), extra]))


def test_single_original_paths_use_its_actual_evidence_name():
    paths = profile.source_paths(profile.ORIGINAL, evidence_name="EVIDENCE.sha256")
    names = [p.name for p in paths]
    assert len(names) == len(set(names)) == 20
    assert "EVIDENCE.sha256" in names and "EVIDENCE-PINS.sha256" not in names
    assert set(profile.ENROLLED) <= set(names)


def test_registered_node_and_header_bytes_are_checked_even_if_ids_and_widths_match():
    data = dict.fromkeys(profile.FROZEN_INPUTS, b"node\told category\n")
    inputs = {k: profile.core.sha(v) for k, v in data.items()}
    profile.check_input_bytes(inputs, data)
    for name in data:
        with pytest.raises(ValueError, match="physical registered input"):
            profile.check_input_bytes(inputs, {**data, name: b"node\tnew category\n"})


def test_independent_writer_inventory_binds_named_single_digests():
    e, s = "a" * 64, "b" * 64
    roles = {"events": (("events", "events.jsonl"), e), "stderr": (("cli.stderr", "stderr"), s)}
    actual = f"| events.jsonl | 451 bytes | `{e}` |\n- stderr (0 bytes) SHA-256: {s}"
    profile.observer_hashes(actual, roles)
    for changed in (actual.replace(e, s), actual.replace("stderr", "old-stderr"), actual + "\n" + actual,
                    actual.replace(e, e + " " + s), actual.replace("events.jsonl", "events.jsonl and stderr")):
        with pytest.raises(ValueError, match="independently bound"):
            profile.observer_hashes(changed, roles)
