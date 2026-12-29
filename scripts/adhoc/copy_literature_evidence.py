"""EdgeMech #1894, 2026-12-28. Copy one verified local library object for review.

Inputs are an identifier, kind, object SHA-256 and new private evidence path.
Outputs are an independent file and a JSON receipt. No retrieval requests,
ingestion or publication. The existing output, if any, must be preserved.
"""

import argparse
import ctypes
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
from pathlib import Path


class UnverifiedOutput(Exception):
    """Publication succeeded, but final checks failed. Preserve the destination."""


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
    if result.returncode == 2:
        raise ValueError("Check lookup arguments and client support for get --local-only")
    if result.returncode == 3:
        raise ValueError("Source not cached or unavailable locally. No retrieval attempted.")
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


def single_file(path, *, directory=None):
    info = os.stat(path, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected a single-link regular file")
    return info


def verified(path, expected, original, *, directory=None):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, dir_fd=directory), "rb") as stream:
        current = os.fstat(stream.fileno())
        if (
            not os.path.samestat(original, current)
            or current.st_nlink != 1
            or current.st_size != original.st_size
            or hashlib.file_digest(stream, "sha256").hexdigest() != expected
        ):
            raise ValueError("Evidence identity or SHA-256 mismatch")
        after = single_file(path, directory=directory)
        if (
            not os.path.samestat(current, after)
            or current.st_size != after.st_size
            or current.st_mtime_ns != after.st_mtime_ns
            or current.st_ctime_ns != after.st_ctime_ns
        ):
            raise ValueError("File changed during verification")
        return after


def publish(directory, staged, name):
    """Atomically rename without replacing a destination or adding a second link."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rename = getattr(libc, "renameatx_np", None)
        flag = 0x00000004  # RENAME_EXCL, sys/stdio.h
    elif sys.platform == "linux":
        rename = getattr(libc, "renameat2", None)
        flag = 1  # RENAME_NOREPLACE, linux/fs.h
    else:
        rename = None
    if rename is None:
        raise OSError("Exclusive rename unavailable on this platform")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(directory, os.fsencode(staged), directory, os.fsencode(name), flag) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)


def export(identifier, kind, expected, output):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("Expected a lowercase object SHA-256")
    source = lookup(identifier, kind, expected)
    if output.name in ("", ".", "..") or "\x00" in output.name:
        raise ValueError("Expected a new filename")
    parent = output.parent.resolve(strict=True)
    library = source.parents[3].stat()
    directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def check_parent():
        pinned = os.fstat(directory)
        if not all(os.path.samestat(pinned, path.stat()) for path in (parent, output.parent)):
            raise ValueError("Review directory changed")
        # Different case or normalization can name the same directory.
        if any(os.path.samestat(library, path.stat()) for path in (parent, *parent.parents)):
            raise ValueError("Choose a review directory outside the library")

    try:
        check_parent()
        if os.path.lexists(output):
            raise FileExistsError(output)
        return copy_to_directory(source, expected, directory, output.name, check_parent)
    finally:
        os.close(directory)


def copy_to_directory(source, expected, directory, name, check_parent):
    original = single_file(source)
    staged = ".review-" + secrets.token_hex(16)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(staged, flags, 0o600, dir_fd=directory)
    created = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as dst:
            os.fchmod(dst.fileno(), 0o600)
            with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
                if not os.path.samestat(original, os.fstat(src.fileno())):
                    raise ValueError("Library object changed before copying")
                shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
            copied = os.fstat(dst.fileno())
        if os.path.samestat(original, copied) or copied.st_size != original.st_size:
            raise ValueError("Expected a separate complete copy")
        verified(source, expected, original)
        verified(staged, expected, copied, directory=directory)
        check_parent()
        publish(directory, staged, name)
    except BaseException:
        try:
            if os.path.samestat(created, os.stat(staged, dir_fd=directory, follow_symlinks=False)):
                os.unlink(staged, dir_fd=directory)
        except FileNotFoundError:
            pass
        raise
    try:
        visible = verified(name, expected, copied, directory=directory)
        verified(source, expected, original)
        check_parent()
        current = single_file(name, directory=directory)
        if not os.path.samestat(visible, current) or visible.st_ctime_ns != current.st_ctime_ns:
            raise ValueError("Review copy changed during source verification")
    except (OSError, ValueError) as error:
        # Never remove a visible name. It may already belong to another writer.
        raise UnverifiedOutput from error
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
    except UnverifiedOutput:
        print(json.dumps({"status": "unverified", "output_created": True}))
        parser.exit(
            1, "Final checks failed. Do not use the output. Inspect it and retry with a new filename.\n"
        )
    except (ValueError, OSError) as error:
        parser.exit(1, f"Evidence copy failed: {error}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
