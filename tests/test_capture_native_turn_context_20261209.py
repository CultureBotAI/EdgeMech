"""Synthetic complete component tests for the 2026-12-09 context capture.

Issues 228/220/267. No real native log, identity, credential, or target is used.
Run with unittest discovery selecting this module. The CLI test uses -I -B.
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts/adhoc/capture_native_turn_context_20261209.py"
SPEC = importlib.util.spec_from_file_location("context_capture_under_test", SOURCE)
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


class ContextCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.actor = str(uuid.uuid4())
        self.turn = str(uuid.uuid4())
        self.old_turn = str(uuid.uuid4())
        self.helper = str(uuid.uuid4())
        self.helper_turn = str(uuid.uuid4())
        self.controls = {
            "model": "synthetic-model", "effort": "synthetic-effort",
            "approval_policy": "synthetic-approval", "approvals_reviewer": "synthetic-reviewer",
            "sandbox_policy": {"type": "synthetic-read-only"},
            "file_system_sandbox_policy": {"entries": []},
            "permission_profile": {"type": "synthetic"}, "cwd": str(self.root),
        }
        self.session = {"type": "session_meta", "timestamp": "synthetic",
                        "payload": {"id": self.actor, "base_instructions": "OMIT_ME"}}
        self.context = {"type": "turn_context", "timestamp": "synthetic",
                        "payload": dict(self.controls, turn_id=self.turn)}
        self.log = self.root / "native.jsonl"
        self.write_log()
        self.baseline = {
            "thread_uuid": self.actor,
            "actual_current_turn": self.old_turn,
            "records": {
                "session": {"payload": {"id": self.actor}},
                "current_context": {"payload": dict(self.controls, turn_id=self.old_turn)},
            },
        }
        baseline = self.write_json("baseline.json", self.baseline)
        acceptance = self.write_json("acceptance.json", {
            "accepted": True, "actual_thread": self.helper, "actual_turn": self.helper_turn,
            "actual_context": {"payload": {"turn_id": self.helper_turn}},
            "controls_differences": [],
        })
        self.request = {
            "schema": capture.SCHEMA,
            "actor": {"thread": self.actor, "turn": self.turn, "rollout": str(self.log),
                      "baseline": baseline},
            "helper": {"thread": self.helper, "turn": self.helper_turn, "acceptance": acceptance},
            "source": capture.file_pin(SOURCE),
            "output_directory": str(self.root / "private-output"),
        }
        self.env = mock.patch.dict(os.environ, {"CODEX_THREAD_ID": self.helper})
        self.env.start()
        self.addCleanup(self.env.stop)

    def write_json(self, name, value):
        path = self.root / name
        path.write_bytes(capture.encode(value))
        return capture.file_pin(path)

    def write_log(self, contexts=None, tail=b""):
        contexts = [self.context] if contexts is None else contexts
        records = [self.session] + contexts
        self.log.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in records) + tail)

    def request_pin(self, value=None):
        return self.write_json("request.json", self.request if value is None else value)

    def run_capture(self, value=None):
        return capture.run_capture(self.request_pin(value), SOURCE)

    def assert_refused(self, request=None):
        with self.assertRaises((capture.CaptureError, OSError, KeyError, ValueError)):
            self.run_capture(request)
        output = Path((request or self.request)["output_directory"])
        self.assertFalse((output / "CONTEXT.json").exists())
        self.assertFalse((output / "RECEIPT.json").exists())

    def test_valid_output_exact_records_modes_and_no_grant(self):
        result = self.run_capture()
        saved = capture.read_pinned(result["context"])
        receipt = capture.read_pinned(result["receipt"])
        self.assertEqual(saved["thread_uuid"], self.actor)
        self.assertEqual(saved["actual_current_turn"], self.turn)
        self.assertEqual(saved["effective_controls"], self.controls)
        self.assertEqual(saved["settings_differences"], {})
        self.assertNotIn("base_instructions", saved["records"]["session"]["payload"])
        self.assertIsNone(saved["grant"])
        self.assertEqual(receipt["native_calls"], 0)
        for row in result.values():
            self.assertEqual(Path(row["path"]).stat().st_mode & 0o777, 0o400)
        locator = saved["records"]["current_context"]["native_locator"]
        raw = self.log.read_bytes()[locator["byte_offset"]:
                                    locator["byte_offset"] + locator["newline_delimited_bytes"]]
        self.assertEqual(capture.sha(raw), locator["newline_delimited_sha256"])
        self.assertEqual(json.loads(raw)["payload"], self.context["payload"])

    def test_isolated_cli_positive(self):
        row = self.request_pin()
        proc = subprocess.run([
            sys.executable, "-I", "-B", str(SOURCE),
            "--request", row["path"], "--request-sha256", row["sha256"],
            "--request-bytes", str(row["bytes"]), "--source-sha256", self.request["source"]["sha256"],
        ], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(set(json.loads(proc.stdout)), {"context", "receipt"})

    def test_cli_requires_isolation(self):
        proc = subprocess.run([
            sys.executable, "-B", str(SOURCE), "--request", "unused",
            "--request-sha256", "0" * 64, "--request-bytes", "1",
            "--source-sha256", self.request["source"]["sha256"],
        ], capture_output=True, text=True, check=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("requires -I -B", proc.stderr)
        self.assertFalse(Path(self.request["output_directory"]).exists())

    def test_relocated_source_has_explicit_independent_output(self):
        relocated = self.root / "distribution" / SOURCE.name
        relocated.parent.mkdir()
        relocated.write_bytes(SOURCE.read_bytes())
        self.request["source"] = capture.file_pin(relocated)
        row = self.request_pin()
        proc = subprocess.run([
            sys.executable, "-I", "-B", str(relocated),
            "--request", row["path"], "--request-sha256", row["sha256"],
            "--request-bytes", str(row["bytes"]), "--source-sha256", self.request["source"]["sha256"],
        ], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(Path(result["context"]["path"]).parent,
                         Path(self.request["output_directory"]))
        self.assertEqual(capture.read_pinned(result["context"])["producer"], self.request["source"])

    def test_failed_capture_preserves_attempt_and_does_not_retry(self):
        self.context["payload"]["model"] = "changed"
        self.write_log()
        self.assert_refused()
        output = Path(self.request["output_directory"])
        self.assertTrue(output.is_dir())
        self.context["payload"] = dict(self.controls, turn_id=self.turn)
        self.write_log()
        with self.assertRaisesRegex(capture.CaptureError, "unoccupied output"):
            self.run_capture()
        self.assertEqual(list(output.iterdir()), [])

    def test_pinned_metadata_symlink_is_refused(self):
        path = Path(self.request["actor"]["baseline"]["path"])
        retained = path.with_name("retained-baseline.json")
        path.rename(retained)
        path.symlink_to(retained)
        self.assert_refused()

    def test_wrong_caller_identity(self):
        with mock.patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.assert_refused()

    def test_wrong_helper_turn(self):
        self.request["helper"]["turn"] = str(uuid.uuid4())
        self.assert_refused()

    def test_wrong_actor_uuid(self):
        self.request["actor"]["thread"] = str(uuid.uuid4())
        self.assert_refused()

    def test_wrong_native_session_identity(self):
        self.session["payload"]["id"] = str(uuid.uuid4())
        self.write_log()
        self.assert_refused()

    def test_selected_stale_turn_is_refused(self):
        old = copy.deepcopy(self.context)
        old["payload"]["turn_id"] = self.old_turn
        self.write_log([old, self.context])
        self.request["actor"]["turn"] = self.old_turn
        self.assert_refused()

    def test_each_changed_control_is_refused(self):
        for field in capture.FIELDS:
            with self.subTest(field=field):
                self.context["payload"] = dict(self.controls, turn_id=self.turn)
                self.context["payload"][field] = {"changed": True}
                self.write_log()
                self.request["output_directory"] = str(self.root / ("output-" + field))
                self.assert_refused()

    def test_missing_control_is_refused(self):
        del self.context["payload"]["permission_profile"]
        self.write_log()
        self.assert_refused()

    def test_repeated_contexts_must_agree(self):
        bad = copy.deepcopy(self.context)
        bad["payload"]["model"] = "different"
        self.write_log([bad, self.context])
        self.assert_refused()

    def test_repeated_equal_contexts_are_preserved(self):
        self.write_log([self.context, self.context])
        result = self.run_capture()
        self.assertEqual(capture.read_pinned(result["context"])["matching_context_count"], 2)

    def test_only_complete_trailing_records_are_used(self):
        self.write_log(tail=b'{"type":"turn_context","payload":')
        result = self.run_capture()
        self.assertEqual(capture.read_pinned(result["context"])["actual_current_turn"], self.turn)

    def test_bounded_tail_alignment(self):
        filler = {"type": "response_item", "payload": {"text": "x" * (capture.TAIL_BYTES + 100)}}
        self.write_log([filler, self.context])
        result = self.run_capture()
        saved = capture.read_pinned(result["context"])
        self.assertGreater(saved["bounded_slice"]["start_byte"], 0)
        self.assertLessEqual(saved["bounded_slice"]["bytes"], capture.TAIL_BYTES)
        self.assertNotIn("response_item", json.dumps(saved))

    def test_no_context_in_bounded_tail(self):
        filler = {"type": "response_item", "payload": {"text": "x" * (capture.TAIL_BYTES + 100)}}
        self.write_log([self.context, filler])
        self.assert_refused()

    def test_bad_source_pin(self):
        self.request["source"]["sha256"] = "0" * 64
        self.assert_refused()

    def test_bad_baseline_hash(self):
        self.request["actor"]["baseline"]["sha256"] = "0" * 64
        self.assert_refused()

    def test_boolean_pin_size(self):
        self.request["actor"]["baseline"]["bytes"] = True
        self.assert_refused()

    def test_duplicate_input_pin_path(self):
        self.request["helper"]["acceptance"] = copy.deepcopy(self.request["actor"]["baseline"])
        self.assert_refused()

    def test_duplicate_json_key(self):
        path = self.root / "duplicate.json"
        path.write_text('{"schema":"first","schema":"second"}')
        with self.assertRaisesRegex(capture.CaptureError, "duplicate JSON"):
            capture.run_capture(capture.file_pin(path), SOURCE)

    def test_unknown_request_key(self):
        self.request["grant"] = 1
        self.assert_refused()

    def test_relative_path(self):
        self.request["actor"]["rollout"] = "native.jsonl"
        self.assert_refused()

    def test_native_symlink(self):
        other = self.root / "other-log"
        self.log.rename(other)
        self.log.symlink_to(other)
        self.assert_refused()

    def test_native_parent_symlink(self):
        real = self.root / "real"
        real.mkdir()
        self.log.rename(real / "native.jsonl")
        linked = self.root / "linked"
        linked.symlink_to(real, target_is_directory=True)
        self.request["actor"]["rollout"] = str(linked / "native.jsonl")
        self.assert_refused()

    def test_native_directory(self):
        self.log.unlink()
        self.log.mkdir()
        self.assert_refused()

    def test_native_fifo_nonblocking_refusal(self):
        self.log.unlink()
        os.mkfifo(self.log)
        self.assert_refused()

    def test_occupied_output(self):
        Path(self.request["output_directory"]).mkdir()
        self.assert_refused()

    def test_dangling_output_symlink(self):
        Path(self.request["output_directory"]).symlink_to(self.root / "missing")
        self.assert_refused()

    def test_no_retry_after_success(self):
        self.run_capture()
        original = (Path(self.request["output_directory"]) / "CONTEXT.json").read_bytes()
        with self.assertRaises(capture.CaptureError):
            self.run_capture()
        self.assertEqual((Path(self.request["output_directory"]) / "CONTEXT.json").read_bytes(), original)

    def test_native_inode_replacement_is_refused(self):
        original_pread = os.pread
        calls = 0

        def swap_after_header(fd, size, offset):
            nonlocal calls
            result = original_pread(fd, size, offset)
            calls += 1
            if calls == 2:
                replacement = self.root / "replacement"
                replacement.write_bytes(self.log.read_bytes())
                os.replace(replacement, self.log)
            return result

        with mock.patch.object(capture.os, "pread", side_effect=swap_after_header):
            with self.assertRaisesRegex(capture.CaptureError, "stable native inode"):
                capture.capture_actor(self.request["actor"], self.baseline,
                                      self.request["helper"], self.request["source"])

    def test_native_content_drift_is_refused(self):
        original_pread = os.pread
        calls = 0

        def mutate_after_header(fd, size, offset):
            nonlocal calls
            result = original_pread(fd, size, offset)
            calls += 1
            if calls == 2:
                raw = self.log.read_bytes()
                self.log.write_bytes(raw.replace(b"synthetic-model", b"synthetic-other"))
            return result

        with mock.patch.object(capture.os, "pread", side_effect=mutate_after_header):
            with self.assertRaises(capture.CaptureError):
                capture.capture_actor(self.request["actor"], self.baseline,
                                      self.request["helper"], self.request["source"])


if __name__ == "__main__":
    unittest.main()

