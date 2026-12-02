"""Render finite literature provenance only; historical sources remain private.
Issues220/228/267; no acquisition, native operation or historical re-execution.
"""
import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path


def require(value, message):
    if not value:
        raise ValueError(message)

def read_file(path):
    path = Path(path)
    require(not any(p.is_symlink() for p in (path, *path.parents)), "symlink input")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode) and before.st_size <= 2_000_000,
            "bounded regular input required",
        )
        raw = stream.read()
        after = os.fstat(stream.fileno())
    require(
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
        "input changed",
    )
    return raw

def check_public(value):
    if isinstance(value, dict):
        for key, item in value.items():
            require(
                key
                not in {
                    "cwd",
                    "argv",
                    "command",
                    "environment",
                    "env",
                    "session_id",
                    "pid",
                    "pgid",
                    "uuid",
                },
                "private field",
            )
            check_public(item)
    elif isinstance(value, list):
        for item in value:
            check_public(item)
    elif isinstance(value, str):
        require(not value.startswith(("/", "~", "file:")), "absolute path")
        require(
            not re.search(
                r"/(?:Users|private|var|tmp)/|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                value,
                re.I,
            ),
            "private path or identity",
        )
        require("\x00" not in value, "NUL value")

def render(data):
    require(data["schema"] == "fresh05-selected-literature-public-companion/v1", "schema")
    require(data["issues"] == [220, 228, 267], "issue scope")
    require(data["publication"]["published"] is False, "candidate only")
    require(data["native_calls"] == 0 and data["calibration_credit"] == data["production_credit"] == 0, "scope")
    require(data["raw_source_body_included"] is False, "source privacy")
    rows = ["# Fresh05 selected literature — provenance candidate", "",
            "Prepared on " + data["prepared_at_utc"] + " for issues220/228/267.", ""]
    rows.extend(data["narrative_paragraphs"])
    rows.extend(["", "| Operation | Actual start | Actual finish | Exit | Outcome | Record SHA256 |",
                 "| --- | --- | --- | ---: | --- | --- |"])
    for op in data["operations"]:
        rows.append("| " + op["label"] + " | " + op["started_at_utc"] + " | "
                    + op["finished_at_utc"] + " | " + str(op["exit_code"]) + " | "
                    + op["outcome"] + " | " + op["record_sha256"] + " |")
    rows.extend(["", "## Historical source and publication boundary", "",
                 "Exact historical code remains privately retained. Its hashes identify immutable bytes; they do not make that code publicly accessible or claim re-execution."])
    for gap in data["execution_source_publication_gaps"]:
        rows.append("- " + gap["item"] + ": " + gap["required_successor"])
    rows.extend(["", "This parameterized renderer accompanies the candidate and performs only local rendering. It did not run the historical operations. The new helpers and this companion are not covered by the earlier native full suite.",
                 "", "The JSON companion retains result, source, review and archive hashes. Raw bodies, private operational paths, native identities, settings and credentials are omitted. Source availability and library publication grant no quotation capacity or native admission.", ""])
    return "\n".join(rows).encode()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    raw = read_file(args.manifest)
    require(hashlib.sha256(raw).hexdigest() == args.manifest_sha256, "manifest hash")
    data = json.loads(raw)
    check_public(data)
    result = render(data)
    target = args.output.absolute()
    require(not any(p.is_symlink() for p in (target, *target.parents)), "symlink output")
    require(target.parent.is_dir(), "existing output parent")
    with os.fdopen(
        os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb"
    ) as stream:
        stream.write(result)
        stream.flush()
        os.fsync(stream.fileno())
    require(read_file(target) == result and read_file(args.manifest) == raw, "readback")
    descriptor = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    print(
        json.dumps(
            {
                "sha256": hashlib.sha256(result).hexdigest(),
                "bytes": len(result),
                "historical_operations_reexecuted": 0,
            },
            sort_keys=True,
        )
    )

if __name__ == "__main__":
    main()
