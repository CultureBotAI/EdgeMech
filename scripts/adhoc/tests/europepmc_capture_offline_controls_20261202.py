"""Offline controls for the prospective EuropePMC capture helper.

No capture/main/import/network operation is executed. Fixtures remain in the
explicit new private fixture directory; they are synthetic, not source evidence.
"""

import argparse
import ast
import copy
import hashlib
import json
import os
import re
import stat
import types
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode

NAMES = {
    "sha",
    "unique",
    "invalid_constant",
    "load",
    "read_pin",
    "TextExtractor",
    "abstract_text",
    "validate_response",
    "read_interpreter",
    "request_parameters",
    "read_inputs",
}


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def identity(path):
    value = path.lstat()
    return {
        "path": str(path),
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
    }


def write(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def run(source, expected, fixtures):
    source_pin = pin(source)
    assert source_pin["sha256"] == expected
    tree = ast.parse(source.read_text())
    selected = [
        n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in NAMES
    ]
    assert {n.name for n in selected} == NAMES
    assert (
        next(
            ast.literal_eval(n.value)
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "READY" for t in n.targets)
        )
        is False
    )
    code = compile(ast.Module(body=selected, type_ignores=[]), str(source), "exec")
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign)
        and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "SOURCE_URL"
    }
    base_env = {
        "hashlib": hashlib,
        "json": json,
        "os": os,
        "stat": stat,
        "re": re,
        "Path": Path,
        "datetime": datetime,
        "timezone": timezone,
        "HTMLParser": HTMLParser,
        "urlencode": urlencode,
        "LIMIT": 2 * 1024 * 1024,
        **constants,
    }
    rows = []
    fixtures.mkdir()

    def environment(name):
        root = fixtures / name
        root.mkdir()
        real = root / "real"
        real.mkdir()
        target = real / "python.bin"
        write(target, b"SYNTHETIC_INTERPRETER_BYTES")
        link = real / "python"
        link.symlink_to(target)
        binding = {
            "invocation_path": str(link),
            "symlink_chain": [{**identity(link), "target": str(target)}],
            "canonical_target": {**identity(target), **pin(target)},
            "version": [3, 13, 2],
            "flags": {
                "isolated": 1,
                "ignore_environment": 1,
                "no_user_site": 1,
                "dont_write_bytecode": True,
            },
        }
        fake = types.SimpleNamespace(
            executable=str(link),
            version_info=(3, 13, 2),
            flags=types.SimpleNamespace(isolated=1, ignore_environment=1, no_user_site=1),
            dont_write_bytecode=True,
        )
        env = {**base_env, "sys": fake}
        exec(code, env)
        return root, real, target, link, binding, fake, env

    def interpreter_case(name, modifier=None, accept=False, regular_reader=False):
        root, real, target, link, binding, fake, env = environment(name)
        if modifier:
            modifier(root, real, target, link, binding, fake, env)
        failure = None
        try:
            if regular_reader:
                env["read_pin"](link, binding["canonical_target"]["sha256"])
            else:
                raw, observed = env["read_interpreter"](binding)
                assert raw == b"SYNTHETIC_INTERPRETER_BYTES"
                assert observed["sha256"] == binding["canonical_target"]["sha256"]
        except (AssertionError, FileNotFoundError, NotADirectoryError) as exc:
            failure = type(exc).__name__
        assert (failure is None) == accept, name
        rows.append(
            {"name": name, "group": "interpreter", "passed": True, "accepted": failure is None}
        )

    interpreter_case("exact-invocation-link-target", accept=True)
    interpreter_case("regular-reader-refuses-link", regular_reader=True)
    for attribute, value in [
        ("executable", "different"),
        ("version_info", (3, 13, 3)),
        ("dont_write_bytecode", False),
    ]:
        interpreter_case(
            "wrong-" + attribute, lambda r, d, t, link_fixture, b, s, e, a=attribute, v=value: setattr(s, a, v)
        )
    for attribute in ("isolated", "ignore_environment", "no_user_site"):
        interpreter_case(
            "wrong-" + attribute, lambda r, d, t, link_fixture, b, s, e, a=attribute: setattr(s.flags, a, 0)
        )

    def changed_link(r, d, t, link_fixture, b, s, e):
        other = d / "other.bin"
        write(other, t.read_bytes())
        new = d / "replacement-link"
        new.symlink_to(other)
        os.replace(new, link_fixture)

    interpreter_case("changed-link-target", changed_link)

    def replaced_link(r, d, t, link_fixture, b, s, e):
        new = d / "replacement-link"
        new.symlink_to(t)
        os.replace(new, link_fixture)

    interpreter_case("replaced-link-same-target", replaced_link)

    def changed_target(r, d, t, link_fixture, b, s, e):
        with t.open("r+b") as stream:
            stream.write(b"X")
            stream.flush()
            os.fsync(stream.fileno())

    interpreter_case("changed-target-bytes", changed_target)

    def replaced_target(r, d, t, link_fixture, b, s, e):
        new = d / "replacement-bin"
        write(new, t.read_bytes())
        os.replace(new, t)

    interpreter_case("replaced-target-same-bytes", replaced_target)

    def symlink_target(r, d, t, link_fixture, b, s, e):
        old = d / "preserved-bin"
        t.rename(old)
        t.symlink_to(old)

    interpreter_case("target-became-link", symlink_target)

    def symlink_parent(r, d, t, link_fixture, b, s, e):
        old = r / "preserved-directory"
        d.rename(old)
        d.symlink_to(old, target_is_directory=True)

    interpreter_case("parent-became-link", symlink_parent)

    def late_link(r, d, t, link_fixture, b, s, e):
        original = e["read_pin"]

        def during(*args):
            result = original(*args)
            replaced_link(r, d, t, link_fixture, b, s, e)
            return result

        e["read_pin"] = during

    interpreter_case("link-changed-during-read", late_link)

    root, _, _, _, binding, _, env = environment("parameters")
    doi = "10.1038/ja.2008.28"
    query = 'DOI:"' + doi + '"'
    url = (
        constants["SOURCE_URL"]
        + "?"
        + urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": "2"})
    )
    fixture_values = {
        "capture_predecessor": b"SYNTHETIC_SOURCE",
        "native_consumer": b"SYNTHETIC_CONSUMER",
        "native_text_extractor": b"SYNTHETIC_EXTRACTOR",
        "actual_library_miss": json.dumps(
            {
                "system_exit_code": 1,
                "pinned_source_before_after": "MATCH",
                "events": [
                    {
                        "function": "retrieve",
                        "function_first_line": 499,
                        "line": 525,
                        "numeric_branch_counts": {"hashes_count": 0, "matches_count": 0},
                    }
                ],
            }
        ).encode(),
        "actual_library_intent": json.dumps(
            {"argv": ["get", "--id", "doi:" + doi, "--kind", "abstract"]}
        ).encode(),
        "prior_tuple_result": json.dumps(
            {"reported_exit": 1, "network_requests_attempted": 1, "postchecks": "MATCH"}
        ).encode(),
        "prior_tuple_response": json.dumps({"hitCount": 0, "resultList": {"result": []}}).encode(),
    }
    fixed = {}
    for name, raw in fixture_values.items():
        path = root / (name + ".json")
        write(path, raw)
        fixed[name] = {key: value for key, value in pin(path).items() if key != "bytes"}
    fixed["python"] = {
        "path": binding["invocation_path"],
        "sha256": binding["canonical_target"]["sha256"],
    }
    review = root / "synthetic-review"
    write(review, b"SYNTHETIC_REVIEW")
    request = {
        "ready": True,
        "capture_source_sha256": expected,
        "source_review": {k: v for k, v in pin(review).items() if k != "bytes"},
        "root_selection": {
            "selected_by": "Root",
            "selected_at_utc": "2026-01-01T00:00:00Z",
            "url": url,
            "maximum_requests": 1,
        },
        "interpreter_binding": binding,
        "fixed_inputs": fixed,
        "doi": doi,
        "output_directory": str(root / "future-output"),
    }
    selected = env["request_parameters"](request)
    assert selected[:4] == (doi, query, url, url.split("?", 1)[1])
    assert len(env["read_inputs"](request, doi, url)) == 9
    rows.append(
        {
            "name": "private-manifest-valid-fixed-provider-and-inputs",
            "group": "parameters",
            "passed": True,
        }
    )
    parameter_mutations = [
        ("disabled", lambda r: r.update(ready=False)),
        ("extra-url", lambda r: r.update(url="https://invalid.example")),
        ("quote-query-injection", lambda r: r.update(doi='10.1234/x" OR anything')),
        ("newline-doi", lambda r: r.update(doi="10.1234/x\n")),
        ("wrong-root-url", lambda r: r["root_selection"].update(url="https://invalid.example")),
        ("multiple-requests", lambda r: r["root_selection"].update(maximum_requests=2)),
        ("boolean-request-count", lambda r: r["root_selection"].update(maximum_requests=True)),
        ("relative-output", lambda r: r.update(output_directory="relative")),
        ("existing-output", lambda r: r.update(output_directory=str(root))),
        ("missing-fixed-input", lambda r: r["fixed_inputs"].pop("native_consumer")),
        (
            "extra-fixed-input",
            lambda r: r["fixed_inputs"].update(extra=r["fixed_inputs"]["native_consumer"]),
        ),
        ("relative-review", lambda r: r["source_review"].update(path="relative")),
        ("malformed-source-hash", lambda r: r.update(capture_source_sha256="bad")),
        ("interpreter-pin-mismatch", lambda r: r["fixed_inputs"]["python"].update(sha256="0" * 64)),
        ("interpreter-version", lambda r: r["interpreter_binding"].update(version=[3, 13, 3])),
        ("interpreter-flags", lambda r: r["interpreter_binding"]["flags"].update(isolated=0)),
        (
            "boolean-interpreter-flag",
            lambda r: r["interpreter_binding"]["flags"].update(isolated=True),
        ),
        (
            "integer-bytecode-flag",
            lambda r: r["interpreter_binding"]["flags"].update(dont_write_bytecode=1),
        ),
    ]
    for name, mutation in parameter_mutations:
        changed = copy.deepcopy(request)
        mutation(changed)
        try:
            env["request_parameters"](changed)
        except (AssertionError, FileNotFoundError, TypeError, ValueError):
            pass
        else:
            raise AssertionError(name)
        rows.append({"name": name, "group": "parameters", "passed": True})
    altered = copy.deepcopy(request)
    altered["fixed_inputs"]["native_consumer"]["sha256"] = "0" * 64
    env["request_parameters"](altered)
    try:
        env["read_inputs"](altered, doi, url)
    except AssertionError:
        pass
    else:
        raise AssertionError("changed evidence bytes accepted")
    rows.append({"name": "wrong-evidence-pin-refused", "group": "parameters", "passed": True})

    base = {
        "hitCount": 1,
        "resultList": {
            "result": [
                {
                    "source": "MED",
                    "id": "99999111",
                    "pmid": "99999111",
                    "doi": doi,
                    "title": "PRIVATE_SYNTHETIC_TITLE",
                    "abstractText": "<p>PRIVATE_SYNTHETIC_ABSTRACT</p>",
                }
            ]
        },
    }
    response = {
        "status": 200,
        "url": url,
        "content_type": "application/json",
        "body_complete": True,
    }

    def identity_case(name, value=None, expected_predicate=None, selected_doi=doi):
        result = env["validate_response"](
            response, json.dumps(base if value is None else value).encode(), None, selected_doi, url
        )
        if expected_predicate is None:
            assert result["identity_verified"] and result["abstract_representation_available"]
            assert (
                result["primary_identity"]["pmid"]
                == (base if value is None else value)["resultList"]["result"][0]["pmid"]
            )
        else:
            assert (
                result["status"] == "REFUSED" and result["failed_predicate"] == expected_predicate
            ), name
        assert "PRIVATE_SYNTHETIC" not in json.dumps(result)
        rows.append({"name": name, "group": "identity", "passed": True})
        return result

    identity_case("returned-real-string-identity")
    identity_case(
        "different-selected-doi-refused",
        expected_predicate="PRIMARY_DOI",
        selected_doi="10.1234/different",
    )
    changed = copy.deepcopy(base)
    changed["resultList"]["result"][0].update(id="18503197", pmid="18503197")
    identity_case("candidate-PMID-only-if-returned", changed)
    for value in ("", None, False, 0, 18503197, "0", "001", " 99999111", "abc"):
        changed = copy.deepcopy(base)
        changed["resultList"]["result"][0]["pmid"] = value
        identity_case("invalid-pmid-" + repr(value), changed, "PRIMARY_PMID")
    for value in ("123", None, 99999111):
        changed = copy.deepcopy(base)
        changed["resultList"]["result"][0]["id"] = value
        identity_case("mismatched-id-" + repr(value), changed, "PRIMARY_ID_PMID_CONSISTENCY")
    for key, value, predicate in (
        ("doi", "10.1/wrong", "PRIMARY_DOI"),
        ("source", "PMC", "PRIMARY_MED_SOURCE"),
        ("pmcid", False, "PRIMARY_PMCID"),
    ):
        changed = copy.deepcopy(base)
        changed["resultList"]["result"][0][key] = value
        identity_case("wrong-" + key, changed, predicate)
    for count in (0, 2, True):
        changed = copy.deepcopy(base)
        changed["hitCount"] = count
        identity_case("count-" + repr(count), changed, "EXACT_ONE_HIT")
    changed = copy.deepcopy(base)
    changed["resultList"]["result"] *= 2
    identity_case("multiple-results-refused", changed, "EXACT_ONE_RESULT")
    for value, predicate in ((None, "ABSTRACT_MISSING"), ("<p></p>", "ABSTRACT_NO_READABLE_TEXT")):
        changed = copy.deepcopy(base)
        changed["resultList"]["result"][0]["abstractText"] = value
        result = identity_case("abstract-" + repr(value), changed, predicate)
        assert result["identity_verified"] and not result["abstract_representation_available"]
    assert pin(source) == source_pin
    return {
        "status": "PASS",
        "source": source_pin,
        "controls": rows,
        "passed": len(rows),
        "groups": {
            name: sum(row["group"] == name for row in rows)
            for name in ("interpreter", "parameters", "identity")
        },
        "fixture_type": "SYNTHETIC_ONLY",
        "provider_calls": 0,
        "capture_or_main_executed": False,
        "native_imports_or_calls": 0,
        "source_before_after": "MATCH",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--fixture-root", required=True, type=Path)
    parser.add_argument("--result", required=True, type=Path)
    args = parser.parse_args()
    started = datetime.now(timezone.utc).isoformat()
    result = run(args.source, args.source_sha256, args.fixture_root)
    result.update(
        started_at_utc=started,
        finished_at_utc=datetime.now(timezone.utc).isoformat(),
        test_source=pin(Path(__file__)),
    )
    write(args.result, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(
        json.dumps(
            {
                "status": result["status"],
                "passed": result["passed"],
                "groups": result["groups"],
                "result_sha256": pin(args.result)["sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
