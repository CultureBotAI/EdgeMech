#!/usr/bin/env python3
"""Offline synthetic controls; writes only an explicit fresh durable output directory."""

import argparse
import copy
import hashlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path

PRODUCER = Path(__file__).resolve().parents[1] / "prepare_neutral_subject_contexts_20261202.py"
SPEC = importlib.util.spec_from_file_location("neutral_context_companion", PRODUCER)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
OUTPUT = None
CONTROLS = []


def write(path, value):
    raw = MODULE.encode(value)
    path.write_bytes(raw)
    return {"path": path.name, "sha256": MODULE.sha(raw), "bytes": len(raw)}


def fixture(label):
    parent = OUTPUT / label
    parent.mkdir()
    root = parent / "inputs"
    root.mkdir()
    rows, metadata = [], []
    identifiers = ["subject-ncbi", "subject-biolink-4.4.0", "subject-biolink-4.4.2"]
    for number, iid in enumerate(identifiers):
        ncbi = number == 0
        version = "synthetic-ncbi-version" if ncbi else iid.removeprefix("subject-biolink-")
        raw = {"path": "evidence/" + iid + ".raw", "sha256": MODULE.sha(("synthetic-" + iid).encode())}
        member = {**raw, "version": version, "role": "raw_authority", "visibility": "coordinator_only"}
        rows.append(member)
        source_version = {"member_version": version, "original_generating_authority_version": None}
        if ncbi:
            source_version.update(retrieved_at="2020-01-01T00:00:00Z", record_update_date="2019/01/01")
        else:
            source_version["header_version"] = version
        metadata.append({
            "inspection_id": iid, "evidence_id": "ctx-synthetic-01-" + iid + "-fixture-01", "input": raw,
            "source_kind": "taxon_authority" if ncbi else "ontology",
            "source_version": source_version,
            "locator": "synthetic TaxId selection" if ncbi else "synthetic classes organism taxon stanza",
            "extent": {} if ncbi else {"start_line": 10, "end_line": 13, "stanza_sha256": "a" * 64},
            "representation": "ncbi_taxaset_xml" if ncbi else "biolink_model_yaml",
            "identifiers": ["NCBITaxon:999001"] if ncbi else ["biolink:OrganismTaxon", "Biolink-Model:" + version],
            "reference": "NCBITaxon:999001" if ncbi else "https://w3id.org/biolink/vocab/",
            "selection": {"taxon_id": "999001"} if ncbi else {"collection": "classes", "key": "organism taxon"},
            "inspection_limits": {"maintained_parser_executed": False, "external_imports_followed": False,
                                  "definition_prose_reproduced": False, "raw_dtd_preserved": True if ncbi else None},
        })
    rows += [{"path": "inert/member-" + str(i), "sha256": "b" * 64, "role": "historical",
              "visibility": "coordinator_only", "version": "synthetic"} for i in range(424)]
    case = {"case_id": "synthetic-01", "occurrence_id": "urn:sha256:" + "c" * 64,
            "primary_inputs": {row["path"]: row["sha256"] for row in rows[:3]},
            "context_classifications": [], "unchanged_binding": "synthetic"}
    selector = {"cases": [case] + [{"case_id": "other-" + str(i), "exact": i} for i in range(9)],
                "runtime": {"unchanged": "synthetic"}, "protocol": "synthetic"}
    meta = {"profile": MODULE.METADATA_PROFILE, "case_id": case["case_id"],
            "occurrence_id": case["occurrence_id"],
            "historical_inspection": {"started_at_utc": "2020-01-02T00:00:00Z",
                                      "finished_at_utc": "2020-01-02T00:00:01Z"},
            "records": metadata,
            "provenance_receipts": [{"label": "synthetic independent metadata", "sha256": "d" * 64, "bytes": 10}]}
    inputs = {
        "selector": write(root / "selector.json", selector),
        "manifest": write(root / "manifest.json", {"files": rows}),
        "metadata": write(root / "metadata.json", meta),
    }
    source = (
        "INSPECTION_FIELDS = " + repr(MODULE.INSPECTION_FIELDS) + "\n"
        "SOURCE_KINDS = " + repr(MODULE.SOURCE_KINDS) + "\n"
        '# prior._read(root, _pin(details["source_review"]), inputs)\n'
    )
    for role, text in {
        "v4_adapter": source,
        "binding": '# primary.get(item["source_review"]["path"])\n',
        "author": "# Synthetic pinned source, never imported.\n",
    }.items():
        path = root / (role + ".py")
        path.write_text(text)
        inputs[role] = {"path": path.name, "sha256": MODULE.sha(path.read_bytes()), "bytes": path.stat().st_size}
    request = {"profile": MODULE.PROFILE, "input_root": str(root), "output_root": str(parent / "result"),
               "inputs": inputs, "case_id": case["case_id"], "output_prefix": ".temp/synthetic-context-successor"}
    return root, request, selector, {"files": rows}, meta


def request_path(root, request, canonical=True):
    path = root.parent / "request.json"
    raw = MODULE.encode(request) if canonical else json.dumps(request).encode()
    path.write_bytes(raw)
    return path, MODULE.sha(raw)


def replace_input(root, request, role, value):
    request["inputs"][role] = write(root / request["inputs"][role]["path"], value)


class Controls(unittest.TestCase):
    def test_complete_neutral_projection_and_preservation(self):
        root, request, selector, manifest, metadata = fixture("positive")
        path, digest = request_path(root, request)
        result = MODULE.produce(path, digest)
        self.assertEqual(result["files"], 7)
        out = Path(request["output_root"])
        self.assertEqual(len(list(out.iterdir())), 7)
        successor = json.loads((out / "SELECTOR.successor.json").read_bytes())
        self.assertEqual(successor["cases"][1:], selector["cases"][1:])
        self.assertEqual(successor["runtime"], selector["runtime"])
        original = copy.deepcopy(successor)
        selected = original["cases"][0]
        self.assertEqual(len(selected["context_classifications"]), 3)
        for row in selected["context_classifications"]:
            del selected["primary_inputs"][row["source_review"]["path"]]
        selected["context_classifications"] = []
        self.assertEqual(original, selector)
        fragment = json.loads((out / "PACKAGE-FRAGMENT.json").read_bytes())
        self.assertEqual(fragment["original427_members"], manifest["files"])
        self.assertEqual(fragment["prospective_data_member_subtotal_excluding_later_selector_and_freeze_products"], 430)
        payloads = json.loads((out / "CONTEXT-PAYLOADS.neutral.json").read_bytes())["records"]
        for row, expected in zip(payloads, metadata["records"], strict=True):
            self.assertEqual(set(row["inspection"]), MODULE.INSPECTION_FIELDS)
            self.assertEqual(row["actual_author_links"], {"axes": None, "dimensions": None, "finding_ids": None})
            self.assertEqual(row["classification"]["input"], expected["input"])
            self.assertEqual(row["canonical_evidence_proposal"]["evidence_id"], expected["evidence_id"])
            review = json.loads((out / (row["inspection_id"] + ".source-review.json")).read_bytes())
            self.assertEqual(review["eligibility"], "none")
            self.assertEqual(review["source_version"], expected["source_version"])
            self.assertEqual(review["inspection_locator"], expected["locator"])
            self.assertFalse(review["historical_inspection"]["fresh_inspection_claimed"])
            self.assertEqual(row["inspection_sha256"], MODULE.sha(MODULE.canonical(row["inspection"])))
            self.assertEqual(row["classification"]["source_review"]["sha256"],
                             MODULE.sha((out / (row["inspection_id"] + ".source-review.json")).read_bytes()))
            MODULE.neutral_check(review)
            self.assertFalse((root / expected["input"]["path"]).exists())
        self.assertEqual(json.loads((root / "selector.json").read_bytes()), selector)
        self.assertEqual(json.loads((root / "manifest.json").read_bytes()), manifest)
        CONTROLS.append("positive-exact-three-and427-plus-nine-case-preservation")

    def test_noncanonical_request_bytes_remain_pinned(self):
        root, request, _, _, _ = fixture("noncanonical")
        path, digest = request_path(root, request, canonical=False)
        before = path.read_bytes()
        MODULE.produce(path, digest)
        self.assertEqual(path.read_bytes(), before)
        CONTROLS.append("positive-raw-request-pin-without-reserialization")

    def test_metadata_and_binding_refusals(self):
        cases = [
            "case", "occurrence", "rating", "native-identity", "private-path", "old-verdict",
            "duplicate-record", "missing-record", "wrong-source-kind", "raw-pin", "primary-pin",
            "member-version", "generating-version", "header-version", "explicit-identifier",
            "locator", "extent", "evidence-id", "old-answer", "parser-claim", "external-imports", "parser-zero", "dtd-one", "dot-prefix", "time-order", "future-inspection", "duplicate-manifest",
            "existing-context", "missing-provenance", "empty-provenance", "contract12", "wrong-binding",
            "author-empty", "output-traversal", "input-traversal", "input-sha", "input-size",
        ]
        for label in cases:
            with self.subTest(label=label):
                root, request, selector, manifest, meta = fixture(label)
                row = meta["records"][0]
                if label == "case":
                    meta["case_id"] = "different"
                elif label == "occurrence":
                    meta["occurrence_id"] = "different"
                elif label == "rating":
                    row["rating"] = "private"
                elif label == "native-identity":
                    row["session_id"] = "not-a-public-source-identity"
                elif label == "private-path":
                    row["locator"] = "/Users/synthetic/private"
                elif label == "old-verdict":
                    row["locator"] = "UNRESOLVED"
                elif label == "duplicate-record":
                    meta["records"][1] = copy.deepcopy(row)
                elif label == "missing-record":
                    meta["records"].pop()
                elif label == "wrong-source-kind":
                    row["source_kind"] = "ontology"
                elif label == "raw-pin":
                    row["input"]["sha256"] = "e" * 64
                elif label == "primary-pin":
                    selector["cases"][0]["primary_inputs"][row["input"]["path"]] = "e" * 64
                elif label == "member-version":
                    row["source_version"]["member_version"] = "different"
                elif label == "generating-version":
                    row["source_version"]["original_generating_authority_version"] = "invented"
                elif label == "header-version":
                    meta["records"][1]["source_version"]["header_version"] = "4.4.9"
                elif label == "explicit-identifier":
                    row["identifiers"] = ["NCBITaxon:999002"]
                elif label == "evidence-id":
                    row["evidence_id"] = "ctx-another-case-source-fixture-01"
                elif label == "old-answer":
                    row["answer"] = "previous private decision"
                elif label == "parser-claim":
                    row["inspection_limits"]["maintained_parser_executed"] = True
                elif label == "external-imports":
                    row["inspection_limits"]["external_imports_followed"] = True
                elif label == "parser-zero":
                    row["inspection_limits"]["maintained_parser_executed"] = 0
                elif label == "dtd-one":
                    row["inspection_limits"]["raw_dtd_preserved"] = 1
                elif label == "dot-prefix":
                    request["output_prefix"] = "."
                elif label == "locator":
                    row["locator"] = ""
                elif label == "extent":
                    meta["records"][1]["extent"]["end_line"] = 1
                elif label == "time-order":
                    meta["historical_inspection"]["started_at_utc"] = "2021-01-01T00:00:00Z"
                elif label == "future-inspection":
                    meta["historical_inspection"]["finished_at_utc"] = "2999-01-01T00:00:00Z"
                elif label == "duplicate-manifest":
                    manifest["files"][-1] = copy.deepcopy(manifest["files"][-2])
                elif label == "existing-context":
                    selector["cases"][0]["context_classifications"] = [{}]
                elif label == "missing-provenance":
                    del meta["provenance_receipts"]
                elif label == "empty-provenance":
                    meta["provenance_receipts"] = []
                elif label == "output-traversal":
                    request["output_prefix"] = "../outside"
                elif label == "input-traversal":
                    request["inputs"]["author"]["path"] = "../outside"
                elif label == "input-sha":
                    request["inputs"]["author"]["sha256"] = "f" * 64
                elif label == "input-size":
                    request["inputs"]["author"]["bytes"] += 1
                replace_input(root, request, "metadata", meta)
                replace_input(root, request, "selector", selector)
                replace_input(root, request, "manifest", manifest)
                if label in {"contract12", "wrong-binding", "author-empty"}:
                    role = {"contract12": "v4_adapter", "wrong-binding": "binding", "author-empty": "author"}[label]
                    target = root / request["inputs"][role]["path"]
                    content = target.read_text()
                    if label == "contract12":
                        content += "INSPECTION_FIELDS = INSPECTION_FIELDS | {'extra'}\n"
                    elif label == "wrong-binding":
                        content = "# unrelated source\n"
                    else:
                        content = ""
                    target.write_text(content)
                    request["inputs"][role]["sha256"] = MODULE.sha(target.read_bytes())
                    request["inputs"][role]["bytes"] = len(target.read_bytes())
                path, digest = request_path(root, request)
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    MODULE.produce(path, digest)
                self.assertFalse(Path(request["output_root"]).exists())
                CONTROLS.append("refusal-" + label)

    def test_exact_request_and_duplicate_json(self):
        for label in ("request-sha", "duplicate-json", "unknown-request"):
            with self.subTest(label=label):
                root, request, _, _, _ = fixture(label)
                if label == "unknown-request":
                    request["extra"] = "not allowed"
                path, digest = request_path(root, request)
                if label == "request-sha":
                    digest = "0" * 64
                if label == "duplicate-json":
                    raw = path.read_bytes().replace(b'"case_id":', b'"case_id": "duplicate", "case_id":', 1)
                    path.write_bytes(raw)
                    digest = MODULE.sha(raw)
                with self.assertRaises(ValueError):
                    MODULE.produce(path, digest)
                self.assertFalse(Path(request["output_root"]).exists())
                CONTROLS.append("refusal-" + label)

    def test_existing_output_and_symlink_input_refuse(self):
        for label in ("existing-output", "symlink-input"):
            with self.subTest(label=label):
                root, request, _, _, _ = fixture(label)
                out = Path(request["output_root"])
                if label == "existing-output":
                    out.mkdir()
                    (out / "sentinel").write_bytes(b"preserve")
                else:
                    path = root / request["inputs"]["author"]["path"]
                    other = root / "retained-source.py"
                    path.rename(other)
                    path.symlink_to(other)
                path, digest = request_path(root, request)
                with self.assertRaises(ValueError):
                    MODULE.produce(path, digest)
                if label == "existing-output":
                    self.assertEqual((out / "sentinel").read_bytes(), b"preserve")
                else:
                    self.assertFalse(out.exists())
                CONTROLS.append("refusal-" + label)


def main():
    global OUTPUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    OUTPUT = args.output.absolute()
    MODULE.absolute(str(OUTPUT))
    OUTPUT.mkdir(mode=0o700)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Controls)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    report = {
        "status": "PASS" if result.wasSuccessful() else "FAIL",
        "tests_run": result.testsRun, "controls": CONTROLS, "control_count": len(CONTROLS),
        "failures": len(result.failures), "errors": len(result.errors),
        "producer_sha256": hashlib.sha256(PRODUCER.read_bytes()).hexdigest(),
        "test_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "scope": "synthetic inputs only; no campaign record regeneration, raw source, native call or network",
    }
    with (OUTPUT / "CONTROL-RESULT.json").open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())

