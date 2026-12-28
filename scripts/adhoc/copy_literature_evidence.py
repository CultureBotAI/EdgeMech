"""EdgeMech #1894, 2026-12-28. Copy one verified local library object for review.

Inputs are an identifier, kind, object SHA-256 and new private evidence path.
Outputs are an independent file and a JSON receipt. No retrieval requests,
ingestion or publication. The existing output, if any, must be preserved.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path


def lookup(identifier, kind, expected):
    command = [
        str(Path.home() / ".local/bin/literature"),
        "get",
        "--local-only",
        "--id",
        identifier,
        "--kind",
        kind,
        "--sha256",
        expected,
    ]
    result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode:
        raise ValueError(f"Local literature lookup failed (exit {result.returncode})")
    data = json.loads(result.stdout)
    if (
        not isinstance(data, dict)
        or data.get("status") != "ok"
        or data.get("operation") != "get"
        or data.get("object_sha256") != expected
        or not isinstance(data.get("local_path"), str)
    ):
        raise ValueError("Library result does not match the requested object")
    source = Path(data["local_path"])
    if (
        not source.is_absolute()
        or source.resolve(strict=True) != source
        or source.parts[-4:] != ("objects", "sha256", expected[:2], expected)
    ):
        raise ValueError("Unexpected library object path")
    return source


def single_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected a single-link regular file")
    return info


def verified(path, expected, original):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        current = os.fstat(stream.fileno())
        if (
            not os.path.samestat(original, current)
            or current.st_nlink != 1
            or current.st_size != original.st_size
            or hashlib.file_digest(stream, "sha256").hexdigest() != expected
            or not os.path.samestat(original, single_file(path))
        ):
            raise ValueError("Evidence identity or SHA-256 mismatch")


def export(identifier, kind, expected, output):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected a lowercase object SHA-256")
    source = lookup(identifier, kind, expected)
    parent = output.parent.resolve(strict=True)
    output = parent / output.name
    if output.is_relative_to(source.parents[3]):
        raise ValueError("Choose a review directory outside the library")
    if os.path.lexists(output):
        raise FileExistsError(output)
    original = single_file(source)
    with tempfile.TemporaryDirectory(dir=parent) as directory:
        staged = Path(directory) / "copy"
        with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
            if not os.path.samestat(original, os.fstat(src.fileno())):
                raise ValueError("Library object changed before copying")
            with staged.open("xb") as dst:
                os.fchmod(dst.fileno(), 0o600)
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())
        copied = single_file(staged)
        if os.path.samestat(original, copied) or copied.st_size != original.st_size:
            raise ValueError("Expected a separate complete copy")
        verified(staged, expected, copied)
        verified(source, expected, original)
        # Publish only our new inode, atomically and without replacing a racing writer.
        # The private staging name disappears before the final checks.
        os.link(staged, output, follow_symlinks=False)
    verified(output, expected, copied)
    verified(source, expected, original)
    return {
        "status": "ok",
        "object_sha256": expected,
        "size_bytes": copied.st_size,
        "source_links": 1,
        "copy_links": 1,
        "independent": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--id", required=True)
    parser.add_argument("--kind", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = export(args.id, args.kind, args.sha256, args.output)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Evidence copy failed: {error}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
