"""Synthetic controls for a mechanical supplied-interpretation companion."""

import argparse
import ast
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

CHECKS = []


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    CHECKS.append(name)


def rejected(name, function, *args):
    try:
        function(*args)
    except (ValueError, TypeError, KeyError, OSError):
        check(name, True)
    else:
        check(name, False)


def sample():
    metadata = {
        "profile": "exposed-applicability-metadata/v1",
        "source": {"sha256": "a" * 64, "bytes": 123},
        "inspection_receipt": {"sha256": "b" * 64, "bytes": 321},
        "inspected_at_utc": "2000-01-01T00:00:00+00:00",
        "inspection_extent": {
            "kind": "ABSTRACT_PRIMARY_METADATA_ONLY",
            "locator": "/resultList/result/0/abstractText",
            "characters": 10,
            "fingerprint": "c" * 64,
        },
        "primary_identity": {"doi": "10.1234/synthetic", "pmid": "123"},
        "prior_artifacts": {
            "neutral_assertion": "d" * 64,
            "original_assessment": "e" * 64,
            "subject_supplement": "f" * 64,
        },
        "rights": "UNKNOWN",
        "fulltext": "UNINSPECTED",
        "quote_capacity": "UNKNOWN",
        "source_body_included": False,
    }
    supplied = {
        "profile": "author-supplied-exposed-applicability/v1",
        "source_sha256": "a" * 64,
        "author_attribution_sha256": "1" * 64,
        "exposure": {"blind": False, "prior_exposure_disclosed": True},
        "dimensions": [
            {
                "dimension": name,
                "availability": "SYNTHETIC_DECLARATION",
                "rationale": "Synthetic author-supplied interpretation.",
            }
            for name in ("organism", "strain", "phenotype", "measurement", "provenance", "modeling")
        ],
        "conclusion": {
            "scope": "INSPECTED_EXTENT_ONLY",
            "summary": "Synthetic supplied conclusion.",
            "supports_retained_positive_claim": False,
            "supports_opposite_claim": False,
        },
        "source_prose_included": False,
        "original_judgments_revised": False,
        "native_admission": False,
    }
    return metadata, supplied


def clone(value):
    return json.loads(json.dumps(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.output.is_absolute() or os.path.lexists(args.output):
        raise ValueError("Fresh durable private fixture output required")
    args.output.mkdir(mode=0o700)
    raw = args.source.read_bytes()
    tree = ast.parse(raw)
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.Assign))]
    scope = {
        "hashlib": hashlib,
        "json": json,
        "os": os,
        "Path": Path,
        "re": re,
        "stat": stat,
        "datetime": datetime,
        "timezone": timezone,
    }
    exec(
        compile(ast.Module(body=nodes, type_ignores=[]), "extracted-mechanical-companion", "exec"),
        scope,
    )
    metadata, supplied = sample()
    started = datetime.now(timezone.utc).isoformat()
    error = None
    try:
        result = scope["compose"](metadata, supplied)
        check(
            "supplied_interpretation_preserved_exactly",
            result["author_supplied_interpretation"] == supplied,
        )
        check("metadata_preserved_exactly", result["declared_inspection_metadata"] == metadata)
        check(
            "no_source_inspection_claim",
            result["source_body_reads"] == 0
            and result["mechanical_checks"]["underlying_source_bytes_or_character_extent_verified"]
            is False,
        )
        check(
            "no_scientific_verification_claim",
            result["scientific_assessments"] == 0
            and result["mechanical_checks"]["rationale_or_conclusion_assessed"] is False,
        )
        other = clone(supplied)
        other["conclusion"]["supports_retained_positive_claim"] = True
        other["dimensions"][2]["availability"] = "ANOTHER_SYNTHETIC_AUTHOR_DECLARATION"
        changed = scope["compose"](metadata, other)
        check("no_hardcoded_historical_verdict", changed["author_supplied_interpretation"] == other)
        changed["author_supplied_interpretation"]["conclusion"]["summary"] = "Changed copy"
        check(
            "inputs_not_mutated", other["conclusion"]["summary"] == "Synthetic supplied conclusion."
        )
        for name, key, value in (
            ("unknown-field", "raw_body", "synthetic"),
            ("rights-upgrade", "rights", "OPEN"),
            ("fulltext-inference", "fulltext", "INSPECTED"),
            ("capacity-inference", "quote_capacity", "AVAILABLE"),
            ("source-prose", "source_body_included", True),
            ("naive-clock", "inspected_at_utc", "2000-01-01T00:00:00"),
        ):
            bad = clone(metadata)
            bad[key] = value
            rejected(name, scope["compose"], bad, supplied)
        for name, field, value in (
            ("bool-bytes", "bytes", True),
            ("zero-bytes", "bytes", 0),
            ("bad-source-hash", "sha256", "wrong"),
        ):
            bad = clone(metadata)
            bad["source"][field] = value
            rejected(name, scope["compose"], bad, supplied)
        bad = clone(metadata)
        bad["inspection_extent"]["characters"] = True
        rejected("bool-character-count", scope["compose"], bad, supplied)
        bad = clone(metadata)
        bad["inspection_extent"]["locator"] = "/fulltext"
        rejected("wrong-inspection-extent", scope["compose"], bad, supplied)
        bad = clone(metadata)
        bad["primary_identity"]["pmid"] = 123
        rejected("numeric-pmid", scope["compose"], bad, supplied)
        for name, field, value in (
            ("mismatched-source", "source_sha256", "9" * 64),
            ("native-admission", "native_admission", True),
            ("original-revision", "original_judgments_revised", True),
            ("literal-prose-attestation", "source_prose_included", True),
            ("unexpected-body", "abstractText", "synthetic"),
        ):
            bad = clone(supplied)
            bad[field] = value
            rejected(name, scope["compose"], metadata, bad)
        bad = clone(supplied)
        bad["exposure"]["blind"] = True
        rejected("blind-transfer", scope["compose"], metadata, bad)
        bad = clone(supplied)
        bad["dimensions"].pop()
        rejected("missing-dimension", scope["compose"], metadata, bad)
        bad = clone(supplied)
        bad["dimensions"][1]["dimension"] = "organism"
        rejected("duplicate-dimension", scope["compose"], metadata, bad)
        bad = clone(supplied)
        bad["conclusion"]["scope"] = "WHOLE_CASE"
        rejected("whole-case-transfer", scope["compose"], metadata, bad)
        for name, text in (
            ("private-path", "Synthetic /home/example/private path"),
            ("native-id", "00000000-0000-0000-0000-000000000000"),
            ("unbounded-rationale", "x" * 4001),
        ):
            bad = clone(supplied)
            bad["dimensions"][0]["rationale"] = text
            rejected(name, scope["compose"], metadata, bad)
        encoded = json.dumps(metadata).encode()
        path = args.output / "metadata.json"
        path.write_bytes(encoded)
        observed, pin = scope["load_json"](path, hashlib.sha256(encoded).hexdigest())
        check("actual_metadata_bytes_hash", observed == metadata and pin["bytes"] == len(encoded))
        rejected("wrong_input_hash", scope["load_json"], path, "0" * 64)
        link = args.output / "metadata-link.json"
        link.symlink_to(path.name)
        rejected("symlink_input", scope["load_json"], link, hashlib.sha256(encoded).hexdigest())
        dup = args.output / "duplicate.json"
        dup.write_bytes(b'{"profile":"a","profile":"b"}')
        rejected(
            "duplicate_key", scope["load_json"], dup, hashlib.sha256(dup.read_bytes()).hexdigest()
        )
        target = args.output / "exclusive.json"
        scope["write_exclusive"](target, b"synthetic")
        rejected("exclusive_no_overwrite", scope["write_exclusive"], target, b"replacement")
        check("first_output_preserved", target.read_bytes() == b"synthetic")
    except BaseException as exc:
        error = type(exc).__name__
        raise
    finally:
        record = {
            "started_at_utc": started,
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "test_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "passed": len(CHECKS),
            "checks": CHECKS,
            "failure_class": error,
            "source_body_reads": 0,
            "scientific_assessments": 0,
            "native_calls": 0,
            "library_calls": 0,
            "scope": "Source-extracted synthetic input/extent/privacy/exclusivity checks only.",
        }
        record_raw = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
        with (args.output / "RESULT.json").open("xb") as stream:
            stream.write(record_raw)
        print(
            json.dumps(
                {
                    "passed": len(CHECKS),
                    "failure_class": error,
                    "result_sha256": hashlib.sha256(record_raw).hexdigest(),
                }
            )
        )


if __name__ == "__main__":
    main()
