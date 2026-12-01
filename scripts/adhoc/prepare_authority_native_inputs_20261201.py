#!/usr/bin/env python3
"""Prepare frozen component import manifest, 2026-12-01; issues220/228/267.
Inputs: exact prior import manifest, frozen composition root and expected pins.
Output: one new private manifest. No copy, Git, replay, admission or state edits.
"""
import argparse
import hashlib
import json
import os
import stat
from pathlib import Path


def read(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("regular file required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError("identity changed")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read()
        final = os.fstat(fd)
    finally:
        os.close(fd)
    def key(value):
        return value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns
    if key(info) != key(final) or key(info) != key(path.lstat()):
        raise ValueError("input changed")
    return raw

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "composition-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--prior-sha256", required=True)
    args = parser.parse_args()
    prior = read(args.prior)
    if digest(prior) != args.prior_sha256:
        raise ValueError("prior import changed")
    entries = json.loads(prior, object_pairs_hook=unique)
    if len(entries) != 14:
        raise ValueError("expected14 frozen predecessor components")
    additions = {
        "src/edgemech/authority_witness_composition.py": "31ab2a2fff4ca4127d0f6779d8347386817bdeae37c3e847c487665d73164dad",
        "tests/test_authority_witness_composition.py": "8a36daa3e103f6f4ecba0c5c33ee3c10bf8e8e4d541852d7b622a452bd8d26f7",
        "scripts/adhoc/contrast_authority_witness_composition_20261201.py": "7a4f94c58c665e27d8245468ed7fe8c6525e32f6c9ce866d8706b03fa71ab57d",
        "docs/plans/authority-witness-composition-20261201.md": "d37fe8ea7c5b4690bc40506889090648823190008afea92caad657fb1b6f0623",
    }
    for name, sha in additions.items():
        entries.append({"source": str(args.composition_root / name), "destination": name, "sha256": sha})
    if len({item["destination"] for item in entries}) != 18:
        raise ValueError("duplicate component")
    for item in entries:
        if digest(read(Path(item["source"]))) != item["sha256"]:
            raise ValueError("frozen component changed")
    if read(args.prior) != prior:
        raise ValueError("prior changed during preparation")
    raw = (json.dumps(entries, indent=2) + "\n").encode()
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(args.output.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    if read(args.output) != raw:
        raise ValueError("readback changed")
    print(json.dumps({"files": len(entries), "manifest_sha256": digest(raw), "scientific_admission": False}, sort_keys=True))

if __name__ == "__main__":
    main()

