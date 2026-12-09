"""Synthetic CLI tests for the recorded-state projection; 2026-12-09.

Issues #228, #220, #267. Uses jq on in-memory synthetic completions only.
No private paths, native modules, filesystem inventories, or historical replay.
Track this file and its filter before running these tests.
"""

import copy
import json
import shutil
import subprocess
import unittest
from pathlib import Path

FILTER = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/extract_recorded_poststate_20261209.jq"
)
PLACED = "ONE_SAVE_REGISTRATION_PLACED_NO_NATIVE_CALL"
SAVED = "ONE_NATIVE_SAVE_RETURN_PRESERVED_NOT_ADMITTED"


class RecordedPoststateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jq = shutil.which("jq")
        if cls.jq is None:
            raise RuntimeError("jq is required for the projection CLI tests")

    def setUp(self):
        self.state = {
            "root": "/synthetic/owner",
            "head": "retained-head",
            "tree": "retained-tree",
            "branch": "retained-branch",
            "files": {"file": {"sha256": "a" * 64, "bytes": 4, "mode": 256}},
            "canonical_files": {},
            "index": {"entry": ["retained", 1]},
            "installed_files": {"module": {"sha256": "b" * 64}},
        }
        self.receipt = {"status": PLACED, "recorded_poststate": self.state}

    def run_filter(self, raw, *, slurp=True):
        argv = [self.jq, "-e", "-S"]
        if slurp:
            argv.append("-s")
        return subprocess.run(
            [*argv, "-f", str(FILTER)],
            input=raw,
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )

    def assert_projection(self, receipt):
        result = self.run_filter(json.dumps(receipt))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        # Canonical encodings keep JSON booleans distinct from integers.
        self.assertEqual(
            json.dumps(json.loads(result.stdout), sort_keys=True),
            json.dumps(receipt["recorded_poststate"], sort_keys=True),
        )
        self.assertEqual(len(result.stdout.strip().split("\n{")), 1)

    def assert_refusal(self, raw, *, slurp=True):
        result = self.run_filter(raw, slurp=slurp)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr)

    def test_placement_projection(self):
        self.assert_projection(self.receipt)

    def test_save_projection(self):
        self.receipt["status"] = SAVED
        self.assert_projection(self.receipt)

    def test_preserves_every_member_and_json_scalar_type(self):
        self.state["additional_retained_metadata"] = {
            "boolean": True,
            "integer": 1,
            "false": False,
            "zero": 0,
            "null": None,
            "nested": ["unicode-\u03b1", {"value": 1.5}],
        }
        self.assert_projection(self.receipt)

    def test_preserves_member_values_despite_input_key_order(self):
        self.receipt["recorded_poststate"] = dict(reversed(list(self.state.items())))
        self.assert_projection(self.receipt)

    def test_empty_stream_refused(self):
        self.assert_refusal("")

    def test_two_completions_refused_before_output(self):
        raw = json.dumps(self.receipt)
        self.assert_refusal(raw + "\n" + raw)

    def test_completion_then_null_refused_before_output(self):
        self.assert_refusal(json.dumps(self.receipt) + "\nnull")

    def test_trailing_malformed_json_refused_before_output(self):
        self.assert_refusal(json.dumps(self.receipt) + "\n{")

    def test_malformed_json_refused(self):
        self.assert_refusal("{")

    def test_top_level_array_is_not_a_completion(self):
        self.assert_refusal(json.dumps([self.receipt]))

    def test_nonobject_completion_refused(self):
        for value in (None, True, 1, "receipt"):
            with self.subTest(value=value):
                self.assert_refusal(json.dumps(value))

    def test_missing_or_unknown_status_refused(self):
        for status in (None, "FAILED", "RUNNING", True, 0):
            with self.subTest(status=status):
                receipt = copy.deepcopy(self.receipt)
                receipt["status"] = status
                self.assert_refusal(json.dumps(receipt))
        receipt = copy.deepcopy(self.receipt)
        del receipt["status"]
        self.assert_refusal(json.dumps(receipt))

    def test_missing_or_nonobject_state_refused(self):
        for value in (None, [], True, 1, "state"):
            with self.subTest(value=value):
                receipt = copy.deepcopy(self.receipt)
                receipt["recorded_poststate"] = value
                self.assert_refusal(json.dumps(receipt))
        receipt = copy.deepcopy(self.receipt)
        del receipt["recorded_poststate"]
        self.assert_refusal(json.dumps(receipt))

    def test_each_missing_owner_member_refused(self):
        for key in self.state:
            with self.subTest(key=key):
                receipt = copy.deepcopy(self.receipt)
                del receipt["recorded_poststate"][key]
                self.assert_refusal(json.dumps(receipt))

    def test_owner_map_arrays_or_scalars_refused(self):
        for key in ("files", "canonical_files", "index", "installed_files"):
            for value in ([], None, True, 1, "map"):
                with self.subTest(key=key, value=value):
                    receipt = copy.deepcopy(self.receipt)
                    receipt["recorded_poststate"][key] = value
                    self.assert_refusal(json.dumps(receipt))

    def test_empty_or_nonstring_identity_refused(self):
        for key in ("root", "head", "tree", "branch"):
            for value in ("", None, [], True, 1):
                with self.subTest(key=key, value=value):
                    receipt = copy.deepcopy(self.receipt)
                    receipt["recorded_poststate"][key] = value
                    self.assert_refusal(json.dumps(receipt))

    def test_ordinary_receipt_without_slurp_refused(self):
        self.assert_refusal(json.dumps(self.receipt), slurp=False)


if __name__ == "__main__":
    unittest.main()
