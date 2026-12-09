"""Synthetic component controls for the prospective saved-artifact comparer.

Date: 2026-12-09; issues 228, 220, 267. No native import, real case or target tree.
Temporary fixtures follow the caller's TMPDIR; no historical readback is replayed.
"""

import copy
import importlib.util
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

import yaml

SOURCE = Path(__file__).parents[1] / "scripts/adhoc/compare_saved_review_artifacts_20261209.py"
SPEC = importlib.util.spec_from_file_location("saved_artifact_comparer", SOURCE)
comparer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(comparer)


class SavedArtifactComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()
        self.addCleanup(self.temporary.cleanup)
        self.owner = self.base / "owner"
        self.private = self.base / "private"
        self.owner.mkdir()
        self.private.mkdir()
        self.review = {
            "review_id": "synthetic-review",
            "scientific_review": True,
            "completion": "partial",
            "verdict": "needs_curation",
            "assessments": [{"axis": str(i), "status": "unavailable"} for i in range(6)],
            "source": {"git_revision": "synthetic", "inputs": [
                {"path": "input-one", "sha256": "1" * 64},
                {"path": "input-two", "sha256": "2" * 64},
            ]},
        }
        self.metadata = {"source": copy.deepcopy(self.review["source"])}
        self.yaml_raw = yaml.safe_dump(self.review, sort_keys=False).encode()
        self.md_raw = b"# Synthetic review\n\n```yaml\n" + self.yaml_raw.rstrip() + b"\n```\n"
        self.pair_paths = {
            "yaml": "reviews/structured/synthetic-review/review.yaml",
            "markdown": "reviews/structured/synthetic-review/review.md",
        }
        self.yaml_path = self.owner / self.pair_paths["yaml"]
        self.md_path = self.owner / self.pair_paths["markdown"]
        self.yaml_path.parent.mkdir(parents=True)
        self.write(self.yaml_path, self.yaml_raw, 0o644)
        self.write(self.md_path, self.md_raw, 0o644)
        old = {"sha256": "a" * 64, "bytes": 1, "mode": 0o644}
        self.before = {
            "root": str(self.owner), "head": "retained-head", "tree": "retained-tree",
            "branch": "retained-branch", "files": {"old": old},
            "canonical_files": {"old": copy.deepcopy(old)},
            "index": {"index-entry": "retained"}, "installed_files": {"module": "retained"},
        }
        self.pair = {
            logical: {"sha256": comparer.sha(raw), "bytes": len(raw), "mode": 0o644}
            for logical, raw in [(self.pair_paths["yaml"], self.yaml_raw),
                                 (self.pair_paths["markdown"], self.md_raw)]
        }
        after = copy.deepcopy(self.before)
        after["files"].update(self.pair)
        after["canonical_files"].update(self.pair)
        guard_before = {"protected": {"original": {"sha256": "b" * 64}},
                        "raw_index": "c" * 64, "stage": "before"}
        guard_after = copy.deepcopy(guard_before)
        guard_after["stage"] = "after"
        self.completion = {
            "pair": self.pair, "recorded_poststate": after,
            "before": guard_before, "after": guard_after,
        }
        self.guard = {
            "before": guard_before, "after": guard_after, "recorded_poststate": after,
            "observed_pair": self.pair, "originals_preserved": True,
        }
        self.counts = {"before": {key: 1 for key in comparer.COUNTS},
                       "after": {"files": 3, "canonical_files": 3, "index": 1,
                                 "installed_files": 1}}
        self.request = self.make_request()

    @staticmethod
    def write(path, raw, mode=0o400):
        path.write_bytes(raw)
        path.chmod(mode)

    @staticmethod
    def pin(path):
        raw = path.read_bytes()
        return {"path": str(path), "sha256": comparer.sha(raw), "bytes": len(raw)}

    def make_request(self):
        values = {"review": self.review, "metadata": self.metadata,
                  "before_state": self.before, "completion": self.completion,
                  "post_guard": self.guard}
        pins = {}
        for name, value in values.items():
            path = self.private / (name + ".json")
            self.write(path, comparer.encode(value))
            pins[name] = self.pin(path)
        pins["yaml"] = self.pin(self.yaml_path)
        pins["markdown"] = self.pin(self.md_path)
        return {"schema": "saved-review-artifact-comparison/v1", "inputs": pins,
                "expected_pair": self.pair_paths, "expected_source_count": 2,
                "expected_counts": self.counts}

    def record_compare(self, saved=None, markdown=None, metadata=None, count=2):
        return comparer.compare_records(
            self.review, self.metadata if metadata is None else metadata,
            self.yaml_raw if saved is None else saved,
            self.md_raw if markdown is None else markdown, count)

    def state_compare(self, before=None, completion=None, guard=None, pair=None, counts=None):
        return comparer.compare_states(
            self.before if before is None else before,
            self.completion if completion is None else completion,
            self.guard if guard is None else guard,
            self.pair_paths if pair is None else pair,
            self.counts if counts is None else counts)

    def cli(self, output, source_hash=None):
        request = self.private / "request.json"
        if not request.exists():
            self.write(request, comparer.encode(self.request))
        pin = self.pin(request)
        return comparer.main([
            "--request", str(request), "--request-sha256", pin["sha256"],
            "--request-bytes", str(pin["bytes"]), "--source-sha256",
            comparer.sha(SOURCE.read_bytes()) if source_hash is None else source_hash,
            "--output", str(output),
        ])

    def test_valid_whole_records_and_exact_pair_state(self):
        result = comparer.compare(self.request)
        self.assertTrue(all(result["record_checks"].values()))
        self.assertTrue(result["state_checks"]["whole_state_extension_equal"])
        self.assertEqual(result["state_checks"]["counts"], self.counts)
        self.assertEqual(result["native_calls"], 0)
        self.assertFalse(result["scientific_approval"])

    def test_pair_mapping_member_order_is_not_semantic(self):
        pair = {"markdown": self.pair_paths["markdown"], "yaml": self.pair_paths["yaml"]}
        _, checks = self.state_compare(pair=pair)
        self.assertTrue(checks["whole_state_extension_equal"])

    def test_cli_exclusive_private_receipt(self):
        output = self.private / "comparison.json"
        self.assertEqual(self.cli(output), 0)
        result = json.loads(output.read_bytes())
        self.assertEqual(result["source"]["sha256"], comparer.sha(SOURCE.read_bytes()))
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o400)
        original = output.read_bytes()
        with self.assertRaises(comparer.ComparisonError):
            self.cli(output)
        self.assertEqual(output.read_bytes(), original)

    def test_wrong_source_refuses_before_output(self):
        output = self.private / "comparison.json"
        with self.assertRaises(comparer.ComparisonError):
            self.cli(output, "0" * 64)
        self.assertFalse(output.exists())

    def test_output_within_owner_refused(self):
        output = self.owner / "comparison.json"
        with self.assertRaises(comparer.ComparisonError):
            self.cli(output)
        self.assertFalse(output.exists())

    def test_changed_review_field_refused(self):
        for key, value in [("verdict", "changed"), ("new", "extra"), ("scientific_review", 1)]:
            with self.subTest(key=key):
                changed = {**self.review, key: value}
                with self.assertRaises(comparer.ComparisonError):
                    self.record_compare(saved=yaml.safe_dump(changed).encode())

    def test_changed_assessment_refused(self):
        changed = copy.deepcopy(self.review)
        changed["assessments"][0]["status"] = "changed"
        with self.assertRaises(comparer.ComparisonError):
            self.record_compare(saved=yaml.safe_dump(changed).encode())

    def test_changed_markdown_structured_block_refused(self):
        changed = {**self.review, "review_id": "different"}
        markdown = b"```yaml\n" + yaml.safe_dump(changed).encode().rstrip() + b"\n```\n"
        with self.assertRaises(comparer.ComparisonError):
            self.record_compare(markdown=markdown)

    def test_markdown_requires_exactly_one_yaml_block(self):
        for markdown in (b"no block", self.md_raw + self.md_raw,
                         self.md_raw.replace(b"```yaml", b"```json")):
            with self.subTest(markdown=markdown[:20]):
                with self.assertRaises(comparer.ComparisonError):
                    self.record_compare(markdown=markdown)

    def test_source_tuples_and_counts_match_original(self):
        changed = copy.deepcopy(self.metadata)
        changed["source"]["inputs"][0]["sha256"] = "0" * 64
        with self.assertRaises(comparer.ComparisonError):
            self.record_compare(metadata=changed)
        for count in (1, 3, True, 0):
            with self.subTest(count=count):
                with self.assertRaises(comparer.ComparisonError):
                    self.record_compare(count=count)

    def test_six_original_assessments_required(self):
        self.review["assessments"].pop()
        with self.assertRaises(comparer.ComparisonError):
            self.record_compare()

    def test_yaml_alias_duplicate_nonjson_and_unsafe_tags_refused(self):
        samples = (b"a: &item [1]\nb: *item\n", b"a: 1\na: 2\n",
                   b"1: value\n", b"a: .nan\n", b"a: 2000-01-01\n",
                   b"a: !!binary YQ==\n", b"!!python/object:builtins.object {}\n")
        for sample in samples:
            with self.subTest(sample=sample):
                with self.assertRaises((comparer.ComparisonError, yaml.YAMLError)):
                    comparer.decode_yaml(sample)

    def test_json_duplicate_nonfinite_and_boolean_distinction(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}'):
            with self.assertRaises(comparer.ComparisonError):
                comparer.decode(raw)
        self.assertFalse(comparer.same({"x": True}, {"x": 1}))
        self.assertTrue(comparer.same({"x": 1}, {"x": 1.0}))
        self.assertFalse(comparer.same([1, 2], [2, 1]))

    def test_old_owner_fields_cannot_drift(self):
        for field in ("head", "tree", "branch", "root", "index", "installed_files",
                      "files", "canonical_files"):
            with self.subTest(field=field):
                changed = copy.deepcopy(self.completion)
                changed["recorded_poststate"][field] = {"different": "value"}
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(completion=changed)

    def test_missing_or_extra_pair_file_refused(self):
        for size in ("missing", "extra"):
            changed = copy.deepcopy(self.completion)
            if size == "missing":
                changed["pair"].pop(self.pair_paths["yaml"])
            else:
                changed["pair"]["third"] = next(iter(changed["pair"].values()))
            with self.subTest(size=size):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(completion=changed)

    def test_existing_pair_is_not_an_extension(self):
        before = copy.deepcopy(self.before)
        before["files"].update(self.pair)
        with self.assertRaises(comparer.ComparisonError):
            self.state_compare(before=before)

    def test_pair_tuple_mode_size_digest_types(self):
        for key, value in (("mode", 0o600), ("bytes", True), ("bytes", 0),
                           ("sha256", "bad")):
            changed = copy.deepcopy(self.completion)
            changed["pair"][self.pair_paths["yaml"]][key] = value
            with self.subTest(key=key, value=value):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(completion=changed)

    def test_expected_counts_cannot_be_wrong_or_boolean(self):
        for value in (0, 4, True):
            counts = copy.deepcopy(self.counts)
            counts["after"]["files"] = value
            with self.subTest(value=value):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(counts=counts)

    def test_protected_or_raw_index_drift_refused(self):
        for field in ("protected", "raw_index"):
            changed = copy.deepcopy(self.completion)
            changed["after"][field] = "changed"
            with self.subTest(field=field):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(completion=changed)

    def test_saved_postguard_must_match(self):
        for field in ("before", "after", "recorded_poststate", "observed_pair",
                      "originals_preserved"):
            guard = copy.deepcopy(self.guard)
            guard[field] = False
            with self.subTest(field=field):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(guard=guard)

    def test_duplicate_wrong_and_oversize_input_pins(self):
        request = copy.deepcopy(self.request)
        request["inputs"]["metadata"] = request["inputs"]["review"]
        with self.assertRaises(comparer.ComparisonError):
            comparer.compare(request)
        for field, value in (("sha256", "0" * 64), ("bytes", True),
                             ("bytes", comparer.LIMIT + 1)):
            row = {**self.request["inputs"]["review"], field: value}
            with self.subTest(field=field):
                with self.assertRaises(comparer.ComparisonError):
                    comparer.pinned(row)

    def test_symlink_and_nonregular_inputs_refused(self):
        link = self.private / "linked.json"
        link.symlink_to(self.private / "review.json")
        with self.assertRaises(OSError):
            comparer.pinned({**self.request["inputs"]["review"], "path": str(link)})
        fifo = self.private / "input.fifo"
        os.mkfifo(fifo)
        with self.assertRaises(comparer.ComparisonError):
            comparer.read_regular(fifo)

    def test_symlink_parent_refused(self):
        link = self.base / "linked"
        link.symlink_to(self.private, target_is_directory=True)
        with self.assertRaises(comparer.ComparisonError):
            comparer.direct_path(str(link / "review.json"))

    def test_occupied_output_symlink_refused(self):
        output = self.private / "comparison.json"
        output.symlink_to(self.private / "absent")
        with self.assertRaises(comparer.ComparisonError):
            self.cli(output)
        self.assertTrue(output.is_symlink())

    def test_actual_pair_mode_and_bytes_must_match_receipt(self):
        self.yaml_path.chmod(0o600)
        with self.assertRaises(comparer.ComparisonError):
            comparer.compare(self.request)
        self.yaml_path.chmod(0o644)
        request = copy.deepcopy(self.request)
        extra = self.yaml_raw + b"\n"
        self.write(self.yaml_path, extra, 0o644)
        request["inputs"]["yaml"] = self.pin(self.yaml_path)
        with self.assertRaises(comparer.ComparisonError):
            comparer.compare(request)

    def test_pair_pin_must_name_recorded_owner_relative_path(self):
        duplicate = self.private / "review.yaml"
        self.write(duplicate, self.yaml_raw, 0o644)
        request = copy.deepcopy(self.request)
        request["inputs"]["yaml"] = self.pin(duplicate)
        with self.assertRaises(comparer.ComparisonError):
            comparer.compare(request)

    def test_pair_names_must_be_relative_distinct_siblings(self):
        for pair in ({"yaml": "/absolute/review.yaml", "markdown": "review.md"},
                     {"yaml": "../review.yaml", "markdown": "review.md"},
                     {"yaml": "a/review.yaml", "markdown": "b/review.md"}):
            with self.subTest(pair=pair):
                with self.assertRaises(comparer.ComparisonError):
                    self.state_compare(pair=pair)

    def test_closed_request_and_input_shapes(self):
        for mutation in ("extra", "missing", "wrong_schema"):
            request = copy.deepcopy(self.request)
            if mutation == "extra":
                request["unexpected"] = True
            elif mutation == "missing":
                del request["inputs"]["post_guard"]
            else:
                request["schema"] = "different"
            with self.subTest(mutation=mutation):
                with self.assertRaises(comparer.ComparisonError):
                    comparer.compare(request)


if __name__ == "__main__":
    unittest.main()
