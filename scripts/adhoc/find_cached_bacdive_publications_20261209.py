"""Find locally readable publications registered to original BacDive DOI keys (2026-12-09).

Reads the frozen typed DOI roster and the local shared-literature catalog. Only matched
publication objects are read. Writes an availability report to stdout without fetching
material, updating the library, or assigning an edge judgment.
"""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROSTER_SHA256 = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
PUBLICATION_KINDS = {"abstract", "fulltext", "pdf", "supplement"}
SHA256 = re.compile(r"[0-9a-f]{64}")


def roster_keys(path, only):
    """Verify the exact raw-reference/bibliography roster before selecting keys."""
    compressed = path.read_bytes()
    if hashlib.sha256(compressed).hexdigest() != ROSTER_SHA256:
        raise ValueError("Unexpected typed BacDive DOI roster")
    keys = set(gzip.decompress(compressed).decode("utf-8").splitlines())
    if only is None:
        return keys
    if only not in keys:
        raise ValueError("Requested DOI is outside the frozen typed roster")
    return {only}


def object_state(root, record):
    """Verify size and content address while reading the selected local object once."""
    digest = record["object_sha256"]
    if not SHA256.fullmatch(digest):
        raise ValueError("Invalid catalog object digest")
    path = root / "objects" / "sha256" / digest[:2] / digest
    checksum = hashlib.sha256()
    size = 0
    prefix = b""
    try:
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                if size == 0:
                    prefix = block[:1024]
                size += len(block)
                checksum.update(block)
    except FileNotFoundError:
        return "catalog_only"
    if not size or size != record["size_bytes"] or checksum.hexdigest() != digest:
        return "object_integrity_failure"
    if record["kind"] == "pdf" and b"%PDF-" not in prefix:
        return "pdf_header_missing"
    return "verified_local_bytes"


def matching_objects(root, catalog, keys):
    """Keep all matching versions and flag records with more than one DOI identity."""
    rows = []
    for record_key, entry in sorted(catalog.items()):
        if entry["kind"] not in PUBLICATION_KINDS:
            continue
        dois = {
            name[4:].casefold()
            for name in entry["identifiers"]
            if name.casefold().startswith("doi:")
        }
        matches = keys & dois
        if not matches:
            continue
        if not SHA256.fullmatch(record_key):
            raise ValueError("Invalid catalog record digest")
        source = (root / "records" / (record_key + ".json")).read_bytes()
        if hashlib.sha256(source).hexdigest() != record_key or json.loads(source) != entry:
            raise ValueError("Catalog listing differs from its persisted record")
        rows.append(
            {
                "matching_dois": sorted(matches),
                "doi_alias_count": len(dois),
                "record_sha256": record_key,
                "object_sha256": entry["object_sha256"],
                "size_bytes": entry["size_bytes"],
                "kind": entry["kind"],
                "state": object_state(root, entry),
            }
        )
    return rows


def main():
    """Read catalog metadata using the configured CLI and record the measurement interval."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", required=True, type=Path)
    parser.add_argument("--only-doi", help="verify one roster key before the full inventory")
    parser.add_argument("--literature", type=Path, default=Path.home() / ".local/bin/literature")
    args = parser.parse_args()
    keys = roster_keys(args.roster, args.only_doi)
    started = datetime.now(timezone.utc).isoformat()
    status = json.loads(subprocess.check_output([args.literature, "status"]))
    if status["status"] != "ok":
        raise ValueError("Shared-literature catalog is unavailable")
    catalog = json.loads(subprocess.check_output([args.literature, "list"]))
    results = matching_objects(Path(status["root"]), catalog, keys)
    report = {
        "host": status["node"],
        "started": started,
        "finished": datetime.now(timezone.utc).isoformat(),
        "roster_sha256": ROSTER_SHA256,
        "only_doi": args.only_doi,
        "selected_roster_keys": len(keys),
        "objects": results,
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
