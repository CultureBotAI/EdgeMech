"""Bind science builders to import-observed local source, 2026-11-28.

Purpose: SCIENCE-TOOLING-SOURCE-ROOT-001, issues220/228. Inputs: executing
builder namespace, loaded helper modules and local EdgeMech modules. Outputs:
in-memory source pins/refusals only; no files, network, package, SAVE or score.
This is a cooperating-process source binding, not hostile interpreter attestation.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from edgemech.census import _read_handle


def require(value, message):
    if not value:
        raise ValueError("Runtime source binding: " + message)


def digest(path):
    with _read_handle(path) as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    require(len(data) <= 4 * 1024 * 1024, "source exceeds bound")
    return hashlib.sha256(data).hexdigest()


def namespaces(owner, helpers):
    """Include the actual loaded local consumers, including transitive imports."""
    candidates = [owner, globals(), *(vars(module) for module in helpers)]
    candidates += [vars(module) for name, module in sorted(sys.modules.items())
                   if (name == "edgemech" or name.startswith("edgemech."))
                   and getattr(module, "__file__", None)]
    return list({id(value): value for value in candidates}.values())


class SourceBinding:
    def __init__(self, owner, helpers):
        self.owner = owner
        self.root = Path(owner["__file__"]).resolve().parents[2]
        self.sources = tuple((namespace, Path(namespace["__file__"]).resolve(),
                              digest(Path(namespace["__file__"]).resolve()))
                             for namespace in namespaces(owner, helpers))

    def check(self, root, inventory=None):
        root = Path(root)
        require(root == self.root == self.owner["ROOT"],
                "requested root differs from executing builder")
        indexed = None if inventory is None else {item["path"]: item["sha256"]
                                                  for item in inventory}
        for namespace, loaded_path, loaded_sha in self.sources:
            require(loaded_path.is_relative_to(root)
                    and Path(namespace["__file__"]).resolve() == loaded_path,
                    "loaded consumer belongs to another source tree")
            require(digest(loaded_path) == loaded_sha, "loaded source bytes changed")
            if indexed is not None:
                relative = str(loaded_path.relative_to(root))
                require(indexed.get(relative) == loaded_sha,
                        "loaded consumer missing or different in runtime inventory")
        return root
