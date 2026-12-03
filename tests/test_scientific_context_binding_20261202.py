"""Synthetic supplemental context contracts; no project imports or native replay.

Issues220/228/267. Extract the exact pure guards/mapping from saved source.
The original binder remains a separate negative control, not a replaced default.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import types
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/adhoc"
NEW = SCRIPTS / "scientific_review_context_binding_20261202.py"
OLD = Path(os.environ.get("EDGEMECH_SUPPLEMENTAL_BASE_BINDING",
                          str(SCRIPTS / "scientific_review_binding_20261201.py")))
OLD_AUTHOR = Path(os.environ.get("EDGEMECH_SUPPLEMENTAL_BASE_AUTHOR",
                                 str(SCRIPTS / "author_m5_review_data_20261116.py")))
NEW_AUTHOR = SCRIPTS / "author_science_context_review_20261202.py"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value, name):
    require(isinstance(value, str) and bool(value.strip()), "Missing " + name)
    return value


def hash_value(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "Invalid hash")


def extracted(path):
    """Execute saved pure definitions only; do not import a project module."""
    tree = ast.parse(path.read_bytes())
    assignments = {"SUPPLEMENTAL_PROFILE", "SUPPLEMENTAL_FIELDS"}
    functions = {"closed", "relative", "pin", "_supplemental_contexts", "_mapping"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in functions:
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in assignments for t in node.targets
        ):
            nodes.append(node)
    namespace = {
        "deepcopy": deepcopy, "Path": Path,
        "rounds": types.SimpleNamespace(require=require, text=text),
        "local": types.SimpleNamespace(
            _hash=hash_value,
            adapter=types.SimpleNamespace(SOURCE_KINDS={"ontology": "authority",
                                                       "taxon_authority": "authority"}),
        ),
    }
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return types.SimpleNamespace(**namespace)


def fixture():
    raw = {"path": "sources/snapshot.rdf", "sha256": "a" * 64}
    review = {"path": "sources/snapshot-review.json", "sha256": "b" * 64}
    original = {"path": "sources/original.xml", "sha256": "c" * 64}
    original_review = {"path": "sources/original-review.json", "sha256": "d" * 64}
    row = {
        "profile": "edgemech-supplemental-nonpaper-context-source/v1-candidate",
        "registration_id": "supplemental-context:synthetic-snapshot",
        "case_id": "synthetic-00", "occurrence_id": "urn:synthetic:occurrence",
        "input": raw, "source_kind": "ontology", "source_review": review,
        "source_version": "retained-snapshot; original-generation-unknown",
        "scope": "context", "eligibility": "none", "proof_verified": False,
    }
    manifest = {
        "files": [
            {**raw, "evidence_ids": [], "role": "context_source",
             "visibility": "coordinator_only", "version": row["source_version"]},
            {**review, "evidence_ids": [], "role": "source_review",
             "visibility": "coordinator_only"},
            {**original, "evidence_ids": ["original-001"], "role": "authority"},
            {**original_review, "evidence_ids": [], "role": "source_review",
             "visibility": "coordinator_only"},
        ],
        "cases": [{"case_id": row["case_id"], "occurrence_id": row["occurrence_id"],
                   "evidence_ids": ["original-001"]}],
    }
    case = {
        "case_id": row["case_id"], "occurrence_id": row["occurrence_id"],
        "primary_inputs": {p["path"]: p["sha256"]
                           for p in (raw, review, original, original_review)},
        "context_classifications": [
            {"input": raw, "source_kind": "ontology", "source_review": review},
            {"input": original, "source_kind": "taxon_authority",
             "source_review": original_review},
        ],
        "supplemental_contexts": [row],
    }
    result = {"inspection_context": {
        "authored-context": {"input": deepcopy(raw), "eligibility": "none",
                             "proof_verified": False},
        "authored-original": {"input": deepcopy(original), "eligibility": "none",
                              "proof_verified": False},
    }}
    canonical = {"evidence": [{"evidence_id": x} for x in result["inspection_context"]]}
    return manifest, case, canonical, {"proofs": []}, result


class SupplementalContextContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.new, cls.old = extracted(NEW), extracted(OLD)

    def run_mapping(self, data, module=None):
        manifest, case, review, sidecar, result = data
        return (module or self.new)._mapping(review, sidecar, result, manifest, case)

    def test_registered_context_is_typed_separately_and_original_unchanged(self):
        data = fixture()
        before = deepcopy(data)
        result = self.run_mapping(data)
        self.assertEqual(data, before)
        supplementary = result["authored-context"]
        self.assertEqual(supplementary["supplemental_context_id"],
                         "supplemental-context:synthetic-snapshot")
        self.assertNotIn("manifest_evidence_id", supplementary)
        self.assertEqual(supplementary["eligibility"], "none")
        self.assertIs(supplementary["proof_verified"], False)
        self.assertEqual(result["authored-original"]["manifest_evidence_id"], "original-001")

    def test_same_new_context_refuses_in_frozen_original_binder(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous or absent original source ID"):
            self.run_mapping(fixture(), self.old)

    def test_unregistered_context_refuses(self):
        data = fixture()
        data[1]["supplemental_contexts"] = []
        with self.assertRaisesRegex(ValueError, "Ambiguous or absent original source ID"):
            self.run_mapping(data)

    def test_registration_closed_fields_and_versions(self):
        changes = [
            ("missing", lambda r: r.pop("profile")),
            ("extra", lambda r: r.update(unreviewed=True)),
            ("profile", lambda r: r.update(profile="unregistered-v2")),
            ("version", lambda r: r.update(source_version="invented-original-release")),
            ("version-null", lambda r: r.update(source_version=None)),
            ("wrong-case", lambda r: r.update(case_id="synthetic-other")),
            ("wrong-occurrence", lambda r: r.update(occurrence_id="urn:other")),
            ("scope", lambda r: r.update(scope="full_source")),
            ("eligibility", lambda r: r.update(eligibility="qualified")),
            ("proof", lambda r: r.update(proof_verified=True)),
            ("truthy-zero", lambda r: r.update(proof_verified=0)),
            ("id-prefix", lambda r: r.update(registration_id="old-id")),
            ("empty-suffix", lambda r: r.update(registration_id="supplemental-context:")),
        ]
        for name, change in changes:
            with self.subTest(change=name):
                data = fixture()
                change(data[1]["supplemental_contexts"][0])
                with self.assertRaises(ValueError):
                    self.run_mapping(data)

    def test_case_and_source_hash_classification_refusals(self):
        changes = [
            ("raw-hash", lambda d: d[1]["supplemental_contexts"][0]["input"].update(sha256="e" * 64)),
            ("review-hash", lambda d: d[1]["supplemental_contexts"][0]["source_review"].update(sha256="e" * 64)),
            ("wrong-review-path", lambda d: d[1]["supplemental_contexts"][0]["source_review"].update(path="other.json")),
            ("review-member-role", lambda d: d[0]["files"][1].update(role="authority")),
            ("review-evidence", lambda d: d[0]["files"][1].update(evidence_ids=["fake"])),
            ("input-role", lambda d: d[0]["files"][0].update(role="authority")),
            ("input-visibility", lambda d: d[0]["files"][0].update(visibility="reviewer")),
            ("primary-hash", lambda d: d[1]["primary_inputs"].update({"sources/snapshot.rdf": "e" * 64})),
            ("no-class", lambda d: d[1]["context_classifications"].pop(0)),
            ("class-kind", lambda d: d[1]["context_classifications"][0].update(source_kind="taxon_authority")),
            ("no-original-case", lambda d: d[0]["cases"].clear()),
            ("original-occurrence", lambda d: d[0]["cases"][0].update(occurrence_id="urn:other")),
            ("path-traversal", lambda d: d[1]["supplemental_contexts"][0]["input"].update(path="../source")),
        ]
        for name, change in changes:
            with self.subTest(change=name):
                data = deepcopy(fixture())
                # Break fixture aliases so a changed registration cannot repin its trusted inputs.
                data = json.loads(json.dumps(data))
                change(data)
                with self.assertRaises(ValueError):
                    self.run_mapping(data)

    def test_duplicate_registration_and_classification_refuse(self):
        for field in ("supplemental_contexts", "context_classifications"):
            with self.subTest(field=field):
                data = fixture()
                data[1][field].append(deepcopy(data[1][field][0]))
                with self.assertRaises(ValueError):
                    self.run_mapping(data)

    def test_cannot_rebind_original_source_or_identity(self):
        data = fixture()
        data[0]["files"][0]["evidence_ids"] = ["original-001"]
        with self.assertRaisesRegex(ValueError, "ID-free"):
            self.run_mapping(data)
        data = fixture()
        data[0]["files"][2]["evidence_ids"].append("supplemental-context:synthetic-snapshot")
        with self.assertRaisesRegex(ValueError, "original supplemental"):
            self.run_mapping(data)

    def test_supplemental_proof_promotion_refuses_for_each_proof_kind(self):
        for kind in ("authority", "jats", "europepmc_abstract", "packet",
                     "structured_authority", "qualified_role_witness"):
            with self.subTest(kind=kind):
                data = fixture()
                proof = data[4]["inspection_context"].pop("authored-context")
                proof.update(evidence_id="authored-context", kind=kind)
                data[3]["proofs"] = [proof]
                with self.assertRaisesRegex(ValueError, "cannot replace original evidence or proof"):
                    self.run_mapping(data)

    def test_context_runtime_capability_refuses(self):
        for field, value in (("eligibility", "qualified"), ("proof_verified", True)):
            with self.subTest(field=field):
                data = fixture()
                data[4]["inspection_context"]["authored-context"][field] = value
                with self.assertRaisesRegex(ValueError, "Context gained proof capability"):
                    self.run_mapping(data)

    def test_fake_explicit_original_id_cannot_bypass(self):
        data = fixture()
        data[4]["inspection_context"]["authored-context"]["manifest_evidence_id"] = "original-001"
        with self.assertRaisesRegex(ValueError, "cannot replace original"):
            self.run_mapping(data)

    def test_actual_return_hash_cannot_drift_from_registered_source(self):
        data = fixture()
        data[4]["inspection_context"]["authored-context"]["input"]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "outside case primary"):
            self.run_mapping(data)

    def test_no_context_or_proof_ids_may_be_omitted_or_overlapped(self):
        data = fixture()
        data[2]["evidence"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete evidence mapping"):
            self.run_mapping(data)
        data = fixture()
        data[3]["proofs"].append({"evidence_id": "authored-context",
                                  "input": data[1]["supplemental_contexts"][0]["input"]})
        with self.assertRaisesRegex(ValueError, "Proof/context IDs overlap"):
            self.run_mapping(data)

    def test_original_proof_mapping_exactly_matches_predecessor(self):
        data = fixture()
        data[1]["supplemental_contexts"] = []
        data[4]["inspection_context"].pop("authored-context")
        data[2]["evidence"] = [{"evidence_id": "authored-original"}]
        original = self.run_mapping(data, self.old)
        self.assertEqual(self.run_mapping(data), original)
        raw = data[4]["inspection_context"].pop("authored-original")["input"]
        data[3]["proofs"] = [{"evidence_id": "authored-original", "input": raw}]
        self.assertEqual(self.run_mapping(data), self.run_mapping(data, self.old))
        data[3]["proofs"][0]["manifest_evidence_id"] = "nonexistent-original"
        for module in (self.old, self.new):
            with self.assertRaisesRegex(ValueError, "Explicit manifest"):
                self.run_mapping(data, module)

    def test_original_unknown_and_ambiguous_source_id_refusals_unchanged(self):
        for ids in ([], ["original-001", "another-original"]):
            with self.subTest(ids=ids):
                data = fixture()
                data[1]["supplemental_contexts"] = []
                data[4]["inspection_context"].pop("authored-context")
                data[2]["evidence"] = [{"evidence_id": "authored-original"}]
                data[0]["files"][2]["evidence_ids"] = ids
                data[0]["cases"][0]["evidence_ids"] = ids
                for module in (self.old, self.new):
                    with self.assertRaisesRegex(ValueError, "Ambiguous or absent"):
                        self.run_mapping(data, module)

    def test_unknown_manifest_version_is_null_without_invented_release(self):
        data = fixture()
        data[0]["files"][0].pop("version")
        data[1]["supplemental_contexts"][0]["source_version"] = None
        mapped = self.run_mapping(data)
        self.assertIsNone(mapped["authored-context"]["source_version"])
        self.assertEqual(mapped["authored-context"]["input"]["sha256"], "a" * 64)
        data[1]["supplemental_contexts"][0]["source_version"] = "invented-RDF-release"
        with self.assertRaisesRegex(ValueError, "retained source version"):
            self.run_mapping(data)

    def test_original_defaults_preserved_by_exact_beforeimage(self):
        self.assertEqual(hashlib.sha256(OLD.read_bytes()).hexdigest(),
                         "b089b435ff7748779d7c740b1ae61058cc1395122d14203e9a6c3a04b5bb3132")
        self.assertEqual(hashlib.sha256(OLD_AUTHOR.read_bytes()).hexdigest(),
                         "cd90011f6e473f7df80d45fc52111a4e470586d648ade96766abe32ebdf0c9b5")

    def test_canonical_author_construction_raw_correspondence(self):
        def functions(path):
            text_value = path.read_text()
            return {n.name: ast.get_source_segment(text_value, n)
                    for n in ast.parse(text_value).body if isinstance(n, ast.FunctionDef)}
        before, after = functions(OLD_AUTHOR), functions(NEW_AUTHOR)
        for name in ("assemble_v4", "_assemble_v4"):
            expected = before[name].replace(
                "import scientific_review_binding_20261201 as binding",
                "import scientific_review_context_binding_20261202 as binding")
            if name == "_assemble_v4":
                expected = expected.replace(
                    '    reader.raw({"path": AUTHOR_HELPER, "sha256": actual_helper})',
                    '    reader.raw({"path": AUTHOR_HELPER, "sha256": actual_helper})\n'
                    '    prior_sha = rounds.digest(Path(prior.__file__).read_bytes())\n'
                    '    rounds.require(prior.AUTHOR_HELPER in files\n'
                    '                   and files[prior.AUTHOR_HELPER]["sha256"] == prior_sha,\n'
                    '                   "Prior canonical author is not the frozen implementation")\n'
                    '    reader.raw({"path": prior.AUTHOR_HELPER, "sha256": prior_sha})')
            self.assertEqual(after[name], expected)


if __name__ == "__main__":
    unittest.main()

