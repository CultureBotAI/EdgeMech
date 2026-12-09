"""Load release-bound Biolink, METPO and KG-Microbe model-checker inputs for the shape audit, 2026-12-09."""

import hashlib
import json
import os
import runpy
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml
from check_bacdive_140893_shape_model_20261209 import ancestry
from replay_bacdive_140893_house_rule_20261209 import BASE, CHECKER, CHECKER_SHA, POLICY_SHA
from verify_bacdive_140893_shape_preparation_20261209 import PACKET, PACKET_SHA, checked, require

HELPER = "kg_microbe/utils/biolink_model.py"
HELPER_SHA = "e3bba06bf045e31633e803e7d73079dd58a662b8b7d9f04a6ccb53e9984d0ef3"
POLICY = "docs/SEMANTIC_MODEL_DECISIONS_20260914.md"
MODEL_FILES = ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml")
SHAPE_ROOT = "https://w3id.org/metpo/1000666"


@contextmanager
def authorities(kg, manifest):
    """Run the historical checker against private copies of the exact verified small inputs."""
    case = yaml.safe_load(checked(PACKET, PACKET_SHA))
    pins = case["authorities"]
    with TemporaryDirectory() as folder:
        root = Path(folder)
        schema = hashlib.sha256()
        for name in MODEL_FILES:
            rel = f"data/raw/{name}"
            data = (kg / rel).read_bytes()
            schema.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        require(schema.hexdigest() == manifest["provenance"]["repository_schema"]["digest"] ==
                pins["release_schema_sha256"], "Release schema differs")
        model = yaml.safe_load((root / "data/raw/biolink-model.yaml").read_bytes())
        require(model["version"] == pins["model_version"], "Biolink version differs")
        for rel, sha in ((CHECKER, CHECKER_SHA), (HELPER, HELPER_SHA), (POLICY, POLICY_SHA)):
            data = subprocess.check_output(["git", "-C", str(kg), "show", f"{BASE}:{rel}"])
            require(hashlib.sha256(data).hexdigest() == sha, f"Changed release-base file {rel}")
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        # Only this historical module is imported by the domain/range checker. Isolate
        # it from any KG-Microbe checkout installed in the environment running BMT.
        require("kg_microbe" not in sys.modules, "Run the checker in a fresh Python process")
        for rel in ("kg_microbe/__init__.py", "kg_microbe/utils/__init__.py"):
            (root / rel).touch()
        env = {"KG_MICROBE_BIOLINK_MODEL": str(root / "data/raw/biolink-model.yaml"),
               "KG_MICROBE_BIOLINK_PREDICATE_MAP": str(root / "data/raw/predicate_mapping.yaml")}
        import bmt

        # The historical helper installs a temporary bmt.Toolkit subclass. Restore
        # its original class and module search state when the native read finishes.
        with patch.dict(os.environ, env), patch.object(bmt, "Toolkit", bmt.Toolkit), \
                patch.object(sys, "path", [str(root), *sys.path]), patch.dict(sys.modules):
            checker = runpy.run_path(str(root / CHECKER))
            require(checker["BIOLINK_VERSION"] == pins["model_version"], "Native versioned BMT required")
            require(Path(sys.modules["kg_microbe.utils.biolink_model"].__file__) == root / HELPER,
                    "Historical checker imported a different model helper")
            [graph] = json.loads(checked(kg / "data/raw/metpo.json", pins["metpo_sha256"]))["graphs"]
            require(graph["meta"]["version"] == pins["metpo_version"], "METPO version differs")
            terms = {node["id"]: node for node in graph["nodes"]}
            require(len(terms) == len(graph["nodes"]), "Duplicate METPO node identity")
            parents = {}
            for edge in graph["edges"]:
                if edge["pred"] == "is_a":
                    parents.setdefault(edge["sub"], set()).add(edge["obj"])
            # Traverse is_a from cell shape once, including indirect descendants.
            shapes = {SHAPE_ROOT}
            while True:
                descendants = {child for child, values in parents.items() if values & shapes}
                if descendants <= shapes:
                    break
                shapes.update(descendants)
            yield checker, model, terms, shapes - {SHAPE_ROOT}, case


def class_ancestry(classes, checker, categories):
    names = []
    for category in categories:
        element = checker["_toolkit"]().get_element(category)
        if element and str(element.name) in classes:
            names.append(str(element.name))
    ancestors = set().union(*(ancestry(classes, name) for name in names))
    complete = bool(categories) and len(names) == len(categories)
    described = complete and all(bool(classes[name].get("description")) for name in names)
    return ancestors, complete, described
