"""Bind the four accession launchers to the accepted index and requested partition (#381/#384, 2026-12-09).

Inputs and outputs follow the existing seven-argument shell launchers. Historical
writers and verifiers retain their exact bytes and publish private evidence.
For another independently verified index, set EDGEMECH_ACCESSION_INDEX_READBACK_SHA256
to its trusted receipt digest. A new coverage index establishes its initial pin
through the original full raw verifier.
"""

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import digest, save_once

TOOLS = Path(__file__).resolve().parent
ACCEPTED_READBACK = "98ad1d47a0dea8fc40109adb8e5e36c18319200ca49528fd0a4c6c056d031c4b"
ACCEPTED_BUILD = "69eef0400fa74ef9b772cfc229bbe0e5856f8b6ff6e05e30fe505a4d4ce555d7"
PIN_ENV = "EDGEMECH_ACCESSION_INDEX_READBACK_SHA256"


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def program(action, variant):
    return [sys.executable, "-B", str(TOOLS / f"{action}_release_accession_{variant}_20261209.py")]


def index_pins(directory, raw):
    index = directory / "accessions.sqlite"
    build = directory / "index-build.json"
    receipt = directory / "index-readback.json"
    external = os.environ.get(PIN_ENV)
    if external is not None and not re.fullmatch(r"[0-9a-f]{64}", external):
        raise ValueError(f"{PIN_ENV} must be an independently obtained SHA-256")
    if raw is not None and not os.path.lexists(index):
        subprocess.run([*program("measure", "coverage"), "index", "--raw", raw, "--out", index,
                        "--receipt", build], check=True)
    build_bytes = build.read_bytes()
    index_sha = load_artifact_json(build_bytes)["index_sha256"]
    if file_sha(index) != index_sha:
        raise ValueError("Accession index differs from its build receipt")
    fresh = raw is not None and not os.path.lexists(receipt)
    if fresh:
        # Establish trust by an actual independent raw verification. Obtain the
        # digest from that verifier's private result, never a pre-existing sibling.
        with TemporaryDirectory(dir=directory) as stage:
            verified = Path(stage) / "index-readback.json"
            subprocess.run([*program("verify", "coverage"), "index", "--index", index,
                            "--index-sha256", index_sha, "--raw", raw, "--receipt", verified], check=True)
            data = verified.read_bytes()
        expected = external or digest(data)
    else:
        data = receipt.read_bytes()
        expected = external or ACCEPTED_READBACK
    if digest(data) != expected:
        raise ValueError("Accession index readback differs from independent SHA-256")
    if expected == ACCEPTED_READBACK and digest(build_bytes) != ACCEPTED_BUILD:
        raise ValueError("Original accepted build receipt differs")
    proof = load_artifact_json(data)
    if (proof.get("mode"), proof.get("verification"), proof.get("index_sha256")) != ("index", "passed", index_sha):
        raise ValueError("Authenticated index readback does not bind this database")
    if fresh:
        save_once(receipt, data)
    return ["--index", index, "--index-sha256", index_sha,
            "--index-readback", receipt, "--index-readback-sha256", expected]


def run(variant, census, catalogue, input_path, pilot, root, part):
    if not re.fullmatch(r"[0-9]+", part):
        raise ValueError("Partition must be nonnegative decimal")
    if root.is_symlink():
        raise ValueError("Private output root must not be a symlink")
    root.mkdir(parents=True, exist_ok=True)
    report = root / f"partition-{part}.json"
    receipt = root / f"partition-{part}-readback.json"
    failure = root / f"partition-{part}-failure.json"
    has_failure_receipt = variant in ("references", "factored")
    outputs = (report, receipt, failure) if has_failure_receipt else (report, receipt)
    if any(os.path.lexists(p) for p in outputs):
        raise ValueError("Partition output exists; preserve and inspect")
    legacy = variant == "coverage"
    common = ["--census", census, "--scope", catalogue / "selected-review-scope-v1",
              "--catalog", catalogue / "doi-full.sqlite", "--verifier-receipt", catalogue / "doi-full-readback-v2.json",
              *index_pins(root if legacy else input_path, input_path if legacy else None)]
    mode = ["partition"] if legacy else []
    writer = [*program("measure", variant), *mode, *common, "--partition", part, "--out", report]
    if has_failure_receipt:
        writer.extend(["--failure-receipt", failure])
    subprocess.run(writer, check=True)
    with TemporaryDirectory(dir=root) as stage:
        checked_receipt = Path(stage) / "readback.json"
        subprocess.run([*program("verify", variant), *mode, *common, "--report", report,
                        "--pilot", pilot, "--receipt", checked_receipt], check=True)
        data = checked_receipt.read_bytes()
    proof = load_artifact_json(data)
    checked_part = proof.get("partition")
    if proof.get("verification") != "passed" or type(checked_part) is not int or checked_part != int(part):
        raise ValueError("Verified receipt does not match the requested partition")
    if proof.get("report_sha256") != file_sha(report):
        raise ValueError("Published report differs from the verifier's readback")
    save_once(receipt, data)
    if receipt.read_bytes() != data:
        raise ValueError("Published partition receipt differs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("coverage", "compact", "references", "factored"))
    for key in ("census", "catalogue", "input_path", "pilot", "root"):
        parser.add_argument(key, type=Path)
    parser.add_argument("partition")
    args = parser.parse_args()
    run(args.variant, args.census, args.catalogue, args.input_path, args.pilot, args.root, args.partition)
