"""Explicit input boundary for the fixed RO-union validation helper successors.

No transport, validator, process or source-tree operation is implemented here.
New public sources are not the sources of the retained historical executions.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

SCHEMA = "ro-union-validation-helper-inputs/v1"
MODULES = frozenset(
    {
        "guard_shared_union_01",
        "validate_shared_union_bound_02",
        "snapshot_shared_union_bound_02",
        "readback_wheel_shared_union_bound_02",
        "shared_overlay_guard",
        "run_core_bound_02",
        "read_group_state_bound_02",
        "guard_combined_02",
        "run_short_bound_02",
        "run_full_bound_02",
        "build_snapshot_bound_02",
        "observe_runtime_bound_03",
        "combined_applied_source_guard",
        "owned_cleanup_inventory_01",
        "owned_cleanup_primitives",
    }
)
ENV_PATH = "RO_UNION_HELPER_INPUTS"
ENV_SHA = "RO_UNION_HELPER_INPUTS_SHA256"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(value):
    require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), "Exact SHA256 required")
    return value


def exact_path(value):
    require(type(value) is str, "Path must be a string")
    path = Path(value)
    require(
        path.is_absolute() and str(path) == value and ".." not in path.parts,
        "Absolute normalized path required",
    )
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Symlink path refused")
    require(
        not path.is_relative_to("/tmp") and not path.is_relative_to("/private/tmp"),
        "Durable path required",
    )
    return path


def read(path, expected):
    path = exact_path(str(path))
    expected = digest(expected)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode) and before.st_size <= 4 * 1024 * 1024,
            "Bounded regular input required",
        )
        raw = stream.read()
        after = os.fstat(stream.fileno())
    require(
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode),
        "Input changed",
    )
    require(hashlib.sha256(raw).hexdigest() == expected, "Input hash mismatch")
    return raw


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def value(item, kind):
    require(item is not None, "Unbound input")
    if kind == "path":
        return str(exact_path(item))
    if kind == "digest":
        return digest(item)
    if kind == "bool":
        require(type(item) is bool, "Boolean required")
        return item
    if kind == "positive_int":
        require(type(item) is int and 0 < item <= 2147483647, "Positive bounded integer required")
        return item
    if kind == "json":
        require(type(item) in (dict, list), "Structured input required")

        def walk(node):
            if isinstance(node, dict):
                for key, child in node.items():
                    require(type(key) is str, "String key required")
                    if key.startswith("/"):
                        exact_path(key)
                    walk(child)
            elif isinstance(node, list):
                for child in node:
                    walk(child)
            elif isinstance(node, str) and node.startswith("/"):
                exact_path(node)
            else:
                require(type(node) in (str, int, float, bool, type(None)), "JSON value required")

        walk(item)
        return item
    raise ValueError("Unknown fixed input kind")


def bind(source, module, fields):
    require(module in MODULES and type(fields) is dict, "Unknown fixed helper")
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--helper-inputs")
    parser.add_argument("--helper-inputs-sha256")
    args, rest = parser.parse_known_args(sys.argv[1:])
    supplied = (args.helper_inputs, args.helper_inputs_sha256)
    inherited = (os.environ.get(ENV_PATH), os.environ.get(ENV_SHA))
    require(all(supplied) or not any(supplied), "Both explicit input arguments required")
    require(all(inherited) or not any(inherited), "Both inherited input bindings required")
    selected = supplied if all(supplied) else inherited
    require(all(selected), "Explicit reviewed helper inputs required; no machine defaults")
    require(
        not all(supplied) or not all(inherited) or supplied == inherited,
        "Conflicting input bindings",
    )
    path, sha = selected
    raw = read(exact_path(path), sha)
    document = json.loads(raw, object_pairs_hook=unique)
    require(
        type(document) is dict
        and set(document)
        == {"schema", "status", "execution_authorized", "helper_sources", "modules"},
        "Closed input record required",
    )
    require(
        document["schema"] == SCHEMA
        and document["status"] == "ROOT_SELECTED_PROSPECTIVE_HELPER_INPUTS",
        "Unissued input record",
    )
    require(document["execution_authorized"] is True, "Execution remains unselected")
    require(
        type(document["modules"]) is dict and set(document["modules"]) <= MODULES,
        "Unknown helper configuration",
    )
    configured = document["modules"].get(module)
    require(
        type(configured) is dict and set(configured) == set(fields), "Exact module fields required"
    )
    source = exact_path(str(Path(source).absolute()))
    sources = document["helper_sources"]
    require(type(sources) is dict and source.name in sources, "Selected helper source required")
    for file in (source, Path(__file__).absolute()):
        pin = sources.get(file.name)
        require(type(pin) is dict and set(pin) == {"sha256", "bytes"}, "Exact source pin required")
        actual = read(file, pin["sha256"])
        require(type(pin["bytes"]) is int and len(actual) == pin["bytes"], "Source size mismatch")
    bound = {name: value(configured[name], kind) for name, kind in fields.items()}
    sys.argv[1:] = rest
    os.environ[ENV_PATH], os.environ[ENV_SHA] = path, sha
    return bound
