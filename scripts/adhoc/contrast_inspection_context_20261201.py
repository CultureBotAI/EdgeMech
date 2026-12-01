"""Fresh-process synthetic guard contrasts for issues220/228/267.

Copies exact source bytes into exclusive private outputs before mutation. This
does not edit maintained modules, run scientific sources or invoke SAVE.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

CASES = {
    "classification": (
        "Context source classification differs from caller",
        "test_independently_frozen_full_bindings_detect_drift[classification]",
    ),
    "paper": (
        "Known paper representation or identifier cannot bypass literal proof",
        "test_paper_raw_alias_relabelled_database_still_refuses",
    ),
    "links": (
        "Inspection context omits or changes canonical applicability links",
        "test_context_cannot_hide_axis_dimension_or_finding_links[dimensions]",
    ),
    "model": (None, "test_context_cannot_replace_exact_object_capability"),
    "no_match": (
        "NO_MATCH permits only nondirectional context-scope literal papers",
        "test_no_match_rejects_directional_partial_or_noncontext_papers[context-supports]",
    ),
    "full_review": (None, "test_independently_frozen_full_bindings_detect_drift[review]"),
    "provenance": (
        "Inspection provenance differs from caller",
        "test_independently_frozen_full_bindings_detect_drift[provenance]",
    ),
    "membership": (
        "Proof/context/canonical/caller ID sets must be disjoint and complete",
        "test_proof_context_union_is_complete_and_disjoint[duplicate]",
    ),
    "timestamp": (None, "test_extra_precision_after_finish_refuses"),
}
CONTROL = "test_full_review_context_and_actual_proofs_keep_distinct_counts"
MODULE = "src/edgemech/occurrence_review_v4.py"
TEST = "tests/test_occurrence_review_v4.py"
CHILD = """import hashlib,json,sys
from pathlib import Path
import pytest
from edgemech import occurrence_review_v4 as m
expected=Path(sys.argv[1]).resolve()
target=Path(sys.argv[2]).resolve()
assert Path(m.__file__).resolve()==expected
assert Path(m.prior.__file__).resolve().parent==expected.parent
assert Path(m.prior.composition.qualification.__file__).resolve().is_relative_to(target)
print(json.dumps({"loaded_adapter":str(expected),"sha256":hashlib.sha256(expected.read_bytes()).hexdigest(),"shared_module":m.prior.composition.qualification.__file__}),flush=True)
raise SystemExit(pytest.main(sys.argv[3:]))
"""


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def record(path, value):
    write(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode())


def mutate(raw, name):
    tree = ast.parse(raw)
    changed = 0
    message = CASES[name][0]

    class Change(ast.NodeTransformer):
        def visit_Call(self, node):
            nonlocal changed
            if (
                name == "timestamp"
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "timestamp"
                and ast.unparse(node.func.value) == "prior.record_review"
            ):
                changed += 1
                value = ast.Call(
                    func=ast.Attribute(value=node.args[0], attr="replace", ctx=ast.Load()),
                    args=[ast.Constant("Z"), ast.Constant("+00:00")],
                    keywords=[],
                )
                return ast.copy_location(
                    ast.Call(
                        func=ast.Attribute(
                            value=ast.Name(id="datetime", ctx=ast.Load()),
                            attr="fromisoformat",
                            ctx=ast.Load(),
                        ),
                        args=[value],
                        keywords=[],
                    ),
                    node,
                )
            return self.generic_visit(node)

        def visit_Expr(self, node):
            nonlocal changed
            call = node.value
            if isinstance(call, ast.Call):
                if message and isinstance(call.func, ast.Name) and call.func.id == "_require":
                    if any(isinstance(x, ast.Constant) and x.value == message for x in call.args):
                        changed += 1
                        call.args[0] = ast.Constant(True)
                if (
                    isinstance(call.func, ast.Attribute)
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "prior"
                ):
                    if name == "model" and call.func.attr == "_model":
                        changed += 1
                        return ast.copy_location(ast.Pass(), node)
                    if name == "full_review" and call.func.attr == "_anchors":
                        changed += 1
                        forged = ast.parse(
                            'base["review_sha256"] = _digest(_canonical(review))'
                        ).body[0]
                        return [ast.copy_location(forged, node), node]
            return self.generic_visit(node)

    tree = Change().visit(tree)
    assert changed == (2 if name == "timestamp" else 1), (name, changed)
    if name == "timestamp":
        tree.body.insert(2, ast.parse("from datetime import datetime").body[0])
    ast.fix_missing_locations(tree)
    return (ast.unparse(tree) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("root", "python", "installed", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    root, output, installed = args.root.resolve(), args.output.absolute(), args.installed.resolve()
    assert output.is_relative_to(root / ".temp") and not output.exists()
    assert not any(p.is_symlink() for p in (output.parent, *output.parents))
    tracked = (
        subprocess.check_output(["git", "-C", str(root), "ls-files", "-z", "src/edgemech"])
        .decode()
        .strip("\0")
        .split("\0")
    )
    paths = [*tracked, MODULE]
    assert len(paths) == len(set(paths))
    sources = {name: (root / name).read_bytes() for name in paths}
    assert sources["src/edgemech/__init__.py"]
    test_sources = {}
    pending = [TEST]
    while pending:
        name = pending.pop()
        if name in test_sources:
            continue
        raw = (root / name).read_bytes()
        test_sources[name] = raw
        for node in ast.walk(ast.parse(raw)):
            imports = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            )
            pending.extend(
                "tests/" + module + ".py" for module in imports if module.startswith("test_")
            )
    target = {
        str(p.relative_to(installed)): digest(p.read_bytes())
        for p in installed.rglob("*")
        if p.is_file()
    }
    output.mkdir(parents=True)
    write(output / "producer.py", Path(__file__).read_bytes())
    write(output / "child.py", CHILD.encode())
    for name, raw in {**sources, **test_sources}.items():
        write(output / "beforeimages" / name, raw)
    record(
        output / "INPUTS.json",
        {
            "source": {k: digest(v) for k, v in sources.items()},
            "tests": {k: digest(v) for k, v in test_sources.items()},
            "installed": target,
        },
    )
    results = {}
    for name in ("control", *CASES):
        leaf = output / name
        for relative, raw in sources.items():
            write(
                leaf / relative,
                mutate(raw, name) if relative == MODULE and name != "control" else raw,
            )
        tests = (
            [CONTROL, *(entry[1] for entry in CASES.values())]
            if name == "control"
            else [CONTROL, CASES[name][1]]
        )
        command = [
            str(args.python),
            "-B",
            str(output / "child.py"),
            str(leaf / MODULE),
            str(installed),
            "-q",
            "-o",
            "pythonpath=",
            "-o",
            "cache_dir=" + str(leaf / "cache"),
            "--basetemp",
            str(leaf / "fixtures"),
            *[str(root / TEST) + "::" + test for test in tests],
        ]
        environment = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(leaf / "src") + ":" + str(root / "tests") + ":" + str(installed),
        )
        start = datetime.now(timezone.utc).isoformat()
        record(
            leaf / "INTENT.json",
            {
                "command": command,
                "cwd": str(root),
                "started_at_utc": start,
                "mutant_sha256": digest((leaf / MODULE).read_bytes()),
            },
        )
        result = subprocess.run(
            command, cwd=root, env=environment, capture_output=True, timeout=120
        )
        write(leaf / "stdout", result.stdout)
        write(leaf / "stderr", result.stderr)
        terminal = {
            "exit_code": result.returncode,
            "started_at_utc": start,
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "stdout_sha256": digest(result.stdout),
            "stderr_sha256": digest(result.stderr),
        }
        record(leaf / "TERMINAL.json", terminal)
        if name == "control":
            assert (
                result.returncode == 0
                and (str(len(CASES) + 1) + " passed").encode() in result.stdout
            ), result.stdout[-2000:]
        else:
            assert (
                result.returncode == 1
                and b"DID NOT RAISE" in result.stdout
                and b"1 failed, 1 passed" in result.stdout
            ), result.stdout[-2000:]
        results[name] = terminal
    assert all((root / p).read_bytes() == raw for p, raw in {**sources, **test_sources}.items())
    assert {
        str(p.relative_to(installed)): digest(p.read_bytes())
        for p in installed.rglob("*")
        if p.is_file()
    } == target
    record(
        output / "RESULT.json",
        {
            "status": "SYNTHETIC_GUARD_CONTRASTS_COMPLETE",
            "results": results,
            "original_source_unchanged": True,
            "installed_target_unchanged": True,
            "real_source_calls": 0,
            "scientific_admission": False,
        },
    )
    print(
        json.dumps(
            {
                "path": str(output / "RESULT.json"),
                "sha256": digest((output / "RESULT.json").read_bytes()),
            }
        )
    )


if __name__ == "__main__":
    main()
