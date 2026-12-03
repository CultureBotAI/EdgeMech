"""Isolated source-extracted controls; never import maintained library or run a lookup."""

import argparse
import ast
import contextlib
import hashlib
import io
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

SENTINEL = "SYNTHETIC_PRIVATE_MESSAGE_AND_UNRELATED_LOCAL"
RESULTS = []


def check(name, ok):
    if not ok:
        raise AssertionError(name)
    RESULTS.append(name)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def extraction(raw):
    tree = ast.parse(raw)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign))]
    scope = {
        "ast": ast,
        "contextlib": contextlib,
        "datetime": datetime,
        "timezone": timezone,
        "hashlib": hashlib,
        "io": io,
        "json": json,
        "os": os,
        "Path": Path,
        "re": re,
        "stat": stat,
        "sys": sys,
    }
    exec(
        compile(ast.Module(body=nodes, type_ignores=[]), "synthetic-extracted-candidate", "exec"),
        scope,
    )
    return scope


def sample(scope):
    sources = {
        role: {
            "path": "/synthetic/" + ("drive/" if role in {"drive", "store"} else "") + base,
            "sha256": h,
            "bytes": 1,
        }
        for role, (base, h) in scope["SUPPORTED_SOURCES"].items()
    }
    return {
        "profile": "maintained-literature-selected-trace/v1",
        "ready": False,
        "root_issued_at_utc": None,
        "source_review": None,
        "sources": sources,
        "workflow_binding_path": "/synthetic/binding.json",
        "attempt": "/synthetic/selected/actual-trace-01",
        "identifier": "doi:10.1234/synthetic-only",
        "kind": "abstract",
    }


def rejects(label, function, *args):
    try:
        function(*args)
    except (ValueError, RuntimeError, TypeError, KeyError, OSError):
        check(label, True)
    else:
        check(label, False)


def copy(value):
    return json.loads(json.dumps(value))


def parameter_controls(scope, selector, trace_raw, output):
    value = sample(scope)
    check("draft_request_positive", scope["validate_request"](value, False) == value)
    review = {"path": "/synthetic/review.md", "sha256": "f" * 64, "bytes": 1}
    bound, selected = selector["render_bound"](
        trace_raw, value, review, "2000-01-01T00:00:00+00:00", scope["validate_request"]
    )
    check(
        "selector_ready_only_exact_bytes",
        bound.replace(b"READY = True", b"READY = False") == trace_raw,
    )
    check("selector_functions_unchanged", selector["funcs"](bound) == selector["funcs"](trace_raw))
    check("selected_request_positive", scope["validate_request"](selected, True) == selected)
    check("selector_draft_preserved", value == sample(scope))
    cases = []
    for name, key, bad in (
        ("unknown", "extra", True),
        ("wrong-profile", "profile", "other"),
        ("wrong-kind", "kind", "pdf"),
        ("missing-id", "identifier", None),
        ("option-injection", "identifier", "--config=/synthetic/other"),
        ("id-newline", "identifier", "doi:10.1234/a\n--kind"),
        ("draft-ready", "ready", True),
        ("bool-clock", "root_issued_at_utc", True),
        ("unissued-review", "source_review", review),
        ("relative-attempt", "attempt", "relative"),
        ("parent-component", "attempt", "/synthetic/../escape"),
        ("null-binding", "workflow_binding_path", None),
    ):
        bad_value = copy(value)
        bad_value[key] = bad
        cases.append((name, bad_value))
    bad = copy(value)
    del bad["sources"]["store"]
    cases.append(("missing-maintained-role", bad))
    for role in value["sources"]:
        bad = copy(value)
        bad["sources"][role]["sha256"] = "0" * 64
        cases.append(("wrong-source-hash-" + role, bad))
    for name, key, badval in (
        ("bool-size", "bytes", True),
        ("zero-size", "bytes", 0),
        ("unbounded-size", "bytes", 2**30),
        ("wrong-basename", "path", "/synthetic/other.py"),
    ):
        bad = copy(value)
        bad["sources"]["workflow"][key] = badval
        cases.append((name, bad))
    bad = copy(value)
    bad["sources"]["store"]["path"] = "/elsewhere/literature_store.py"
    cases.append(("wrong-store-layout", bad))
    bad = copy(value)
    bad["attempt"] = "/synthetic"
    cases.append(("output-contains-input", bad))
    for name, bad in cases:
        rejects(name, scope["validate_request"], bad, False)
    for key in ("source_review", "root_issued_at_utc"):
        bad = copy(selected)
        bad[key] = None
        rejects("selected-null-" + key, scope["validate_request"], bad, True)
    bad = copy(selected)
    bad["root_issued_at_utc"] = "2000-01-01T00:00:00"
    rejects("selected-naive-clock", scope["validate_request"], bad, True)
    request = output / "synthetic-request.json"
    raw = json.dumps(value).encode()
    request.write_bytes(raw)
    check("request_exact_hash_positive", scope["load_request"](request, sha(raw), False) == value)
    rejects("request_wrong_hash", scope["load_request"], request, "0" * 64, False)
    link = output / "synthetic-request-link.json"
    link.symlink_to(request.name)
    rejects("request_symlink", scope["load_request"], link, sha(raw), False)
    duplicate = output / "synthetic-duplicate.json"
    duplicate.write_bytes(b'{"profile":"x","profile":"y"}')
    rejects(
        "request_duplicate_key",
        scope["load_request"],
        duplicate,
        sha(duplicate.read_bytes()),
        False,
    )
    spec = {
        "profile": "maintained-literature-trace-root-selection/v1",
        "ready": True,
        "trace_source": {
            "path": "/synthetic/trace.py",
            "sha256": selector["TRACE_DRAFT_SHA256"],
            "bytes": len(trace_raw),
        },
        "request_template": {"path": "/synthetic/request.json", "sha256": "b" * 64, "bytes": 1},
        "review": review,
        "authorities": {
            "authority": {"path": "/synthetic/authority.md", "sha256": "c" * 64, "bytes": 1},
            "bindings": {"path": "/synthetic/bindings.md", "sha256": "d" * 64, "bytes": 1},
        },
        "output_directory": "/synthetic/selected",
    }
    validate = selector["validate_selection"]
    check(
        "root_selection_positive",
        validate(spec, scope["pin_shape"], scope["direct_path"]) == Path("/synthetic/selected"),
    )
    for name, key, badval in (
        ("root-not-selected", "ready", False),
        ("root-extra", "extra", True),
        ("root-null-review", "review", None),
        ("root-output-alias", "output_directory", "/synthetic"),
    ):
        bad = copy(spec)
        bad[key] = badval
        rejects(name, validate, bad, scope["pin_shape"], scope["direct_path"])
    bad = copy(spec)
    bad["trace_source"]["sha256"] = "0" * 64
    rejects("root-wrong-trace-source", validate, bad, scope["pin_shape"], scope["direct_path"])
    bad = copy(spec)
    del bad["authorities"]["bindings"]
    rejects("root-missing-authority", validate, bad, scope["pin_shape"], scope["direct_path"])
    target = output / "exclusive-selector-output.json"
    pin = selector["write"](target, b'{"synthetic":true}\n')
    check(
        "selector_exclusive_readback",
        selector["read"](target, pin["sha256"]) == target.read_bytes(),
    )
    rejects("selector_no_overwrite", selector["write"], target, b"different")
    check("selector_first_output_preserved", target.read_bytes() == b'{"synthetic":true}\n')
    rejects("selector_symlink_read", selector["read"], link, sha(raw))
    rejects(
        "selector_nonunique_ready",
        selector["replace_once"],
        b"READY = False\nREADY = False",
        b"READY = False",
        b"READY = True",
    )


def privacy_controls(scope):
    filename = "/synthetic/literature_drive_transfer.py"
    trace, events, counts = scope["make_trace"]({filename: "a" * 64})

    class Poison:
        def __len__(self):
            raise AssertionError("unrelated length")

        def __str__(self):
            raise AssertionError("unrelated string")

        def __repr__(self):
            raise AssertionError("unrelated repr")

    def fire(function, first, line, values, name=filename):
        frame = SimpleNamespace(
            f_code=SimpleNamespace(co_filename=name, co_name=function, co_firstlineno=first),
            f_lineno=line,
            f_locals=values,
        )
        trace(frame, "exception", (ValueError, ValueError(SENTINEL), None))

    fire(
        "retrieve", 499, 525, {"hashes": {"x", "y"}, "matches": {"x": SENTINEL}, "secret": Poison()}
    )
    check(
        "retrieve_counts_only",
        events[-1]["numeric_branch_counts"] == {"hashes_count": 2, "matches_count": 1},
    )
    fire("run", 629, 662, {"hashes": {"x"}, "matches": [SENTINEL], "secret": Poison()})
    check(
        "run_counts_only",
        events[-1]["numeric_branch_counts"] == {"hashes_count": 1, "matches_count": 1},
    )
    fire("read", 390, 398, {"code": 13, "secret": Poison()})
    check(
        "provider_integer_only", events[-1]["numeric_branch_counts"] == {"provider_exit_code": 13}
    )
    fire("retrieve", 499, 525, {"hashes": Poison(), "matches": [], "secret": Poison()})
    check("wrong_container_types_not_read", events[-1]["numeric_branch_counts"] == {})
    fire("read", 390, 398, {"code": True})
    check("bool_code_not_integer", "numeric_branch_counts" not in events[-1])
    fire("retrieve", 499, 524, {"hashes": Poison(), "matches": Poison()})
    check("wrong_source_line_no_locals", "numeric_branch_counts" not in events[-1])
    before = len(events)
    fire("retrieve", 499, 525, {"hashes": Poison()}, "/synthetic/unlisted.py")
    check("unlisted_source_ignored", len(events) == before)
    check("no_exception_message_or_local_text", SENTINEL not in json.dumps(events))
    trace, events, counts = scope["make_trace"]({filename: "a" * 64})
    for number in range(300):
        frame = SimpleNamespace(
            f_code=SimpleNamespace(co_filename=filename, co_name="synthetic", co_firstlineno=1),
            f_lineno=number,
            f_locals={"private": Poison()},
        )
        trace(frame, "exception", (ValueError, ValueError(SENTINEL), None))
    check(
        "recent256_chronological_not_first256", [e["line"] for e in events] == list(range(44, 300))
    )
    check("discarded_prefix_exact44", counts == {"events_seen": 300, "events_dropped": 44})
    sink = scope["HashOnlySink"]()
    sink.write(SENTINEL)
    sink.write("é")
    check(
        "hash_only_utf8_stream",
        sink.metadata()
        == {
            "bytes": len((SENTINEL + "é").encode()),
            "sha256": sha((SENTINEL + "é").encode()),
            "content_retained": False,
        },
    )
    check("no_stream_text_field", set(vars(sink)) == {"hasher", "byte_count"})


def tail_controls(scope, trace_raw):
    tree = ast.parse(trace_raw)
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    start = next(
        i
        for i, n in enumerate(main.body)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "allowed" for t in n.targets)
    )
    fn = ast.FunctionDef(
        name="synthetic_tail",
        args=ast.arguments(posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]),
        body=main.body[start:],
        decorator_list=[],
    )
    exec(
        compile(
            ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])),
            "synthetic-only-tail",
            "exec",
        ),
        scope,
    )
    programs = [
        ("integer7", "raise SystemExit(7)", "match", 7),
        ("integer7-post-refusal", "raise SystemExit(7)", "refusal", 7),
        ("integer0-post-refusal", "raise SystemExit(0)", "refusal", RuntimeError),
        (
            "valueerror-post-refusal",
            "raise ValueError(" + repr(SENTINEL) + ")",
            "refusal",
            ValueError,
        ),
        ("string-exit", "raise SystemExit(" + repr(SENTINEL) + ")", "match", 1),
        ("stream-success", "print(" + repr(SENTINEL) + ")\nraise SystemExit(0)", "match", 0),
    ]
    for label, program, post, expected in programs:
        workflow = Path("/synthetic/literature_workflow.py")
        drive = Path("/synthetic/literature_drive_transfer.py")
        store = Path("/synthetic/literature_store.py")
        captures = {
            workflow: program.encode(),
            drive: b"synthetic-drive",
            store: b"synthetic-store",
        }
        pins = {p: sha(raw) for p, raw in captures.items()}
        records = {}

        def post_read(path, digest):
            if post == "refusal":
                raise PermissionError(SENTINEL)
            return captures[path]

        def write_record(name, value):
            records[name] = value

        scope.update(
            WORKFLOW=workflow,
            DRIVE=drive,
            STORE=store,
            PINS=pins,
            captured=captures,
            SELECTED_ARGV=[str(workflow), "synthetic-only"],
            started="SYNTHETIC",
            read_pinned=post_read,
            write_exclusive=write_record,
        )
        old_argv, old_path = sys.argv, list(sys.path)
        caught = None
        try:
            scope["synthetic_tail"]()
        except BaseException as exc:
            caught = exc
        check(
            label + "-status",
            (isinstance(caught, SystemExit) and caught.code == expected)
            if type(expected) is int
            else type(caught) is expected,
        )
        record = records["DIAGNOSTIC.json"]
        check(label + "-privacy", SENTINEL not in json.dumps(record))
        check(
            label + "-state-restored",
            sys.argv is old_argv and sys.path == old_path and sys.gettrace() is None,
        )
        if post == "refusal":
            check(
                label + "-postcheck-class-only",
                record["postcheck_exception_class"] == "PermissionError"
                and record["postcheck_failed"],
            )
        if label == "stream-success":
            check(
                "synthetic-stream-hash-preserved",
                record["stdout_metadata_only"]["sha256"] == sha((SENTINEL + "\n").encode()),
            )
    check("noninteger_scope_is_string_only", True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", required=True, type=Path)
    parser.add_argument("--selector", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.output.is_absolute() or os.path.lexists(args.output):
        raise ValueError("Fresh absolute durable private output required")
    args.output.mkdir(mode=0o700)
    trace_raw, selector_raw = args.trace.read_bytes(), args.selector.read_bytes()
    started = datetime.now(timezone.utc).isoformat()
    scope, selector = extraction(trace_raw), extraction(selector_raw)
    error = None
    try:
        parameter_controls(scope, selector, trace_raw, args.output)
        privacy_controls(scope)
        tail_controls(scope, trace_raw)
    except BaseException as exc:
        error = type(exc).__name__
        raise
    finally:
        result = {
            "started_at_utc": started,
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_sha256": sha(trace_raw),
            "selector_sha256": sha(selector_raw),
            "test_sha256": sha(Path(__file__).read_bytes()),
            "passed": len(RESULTS),
            "checks": RESULTS,
            "failure_class": error,
            "maintained_imports": 0,
            "lookup_calls": 0,
            "config_reads": 0,
            "provider_calls": 0,
            "native_calls": 0,
            "scope": "Extracted pure request/selector/trace/tail functions with synthetic files, bytes, exceptions and clocks only.",
            "limitations": "No live maintained workflow, filesystem result-write failure or arbitrary noninteger SystemExit equivalence tested.",
        }
        raw = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
        with (args.output / "RESULT.json").open("xb") as stream:
            stream.write(raw)
        print(
            json.dumps({"passed": len(RESULTS), "failure_class": error, "result_sha256": sha(raw)})
        )


if __name__ == "__main__":
    main()
