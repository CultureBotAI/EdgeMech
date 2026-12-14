"""Attach DOI locators to the 25 previously verified BacDive sidecars (EdgeMech, 2026-12-09).

Inputs are the frozen accepted sidecar map, original sidecars and DOI catalogue.
Output is a private, replayable JSON bundle for scientific review.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from bacdive_citation_cases_20261208 import CANARY_ID
from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import RAW_SHA, save_once
from queue_remaining_bacdive_citations_20261208 import checked_sidecars

# The independent raw-file replay on M5 accepted these immutable SQLite files.
CATALOG_SHA256 = {
    "canary": "8e3c2d538b97b9a71f1b91f71542df4e47d4a20af3f77887f8b05e186a44008e",
    "full": "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8",
}


@contextmanager
def verified_catalog(catalog, phase):
    if not catalog.is_file() or catalog.is_symlink():
        raise ValueError("Expected a regular catalogue file")
    identity = catalog.stat()
    with catalog.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    accepted = [phase] if phase == "full" else ["canary", "full"]
    source_phase = next((name for name in accepted if CATALOG_SHA256[name] == actual), None)
    if source_phase is None:
        raise ValueError("Catalogue digest differs from independent raw-file readback")
    with closing(sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("BEGIN")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        checks = {"schema_version": "1", "raw_sha256": RAW_SHA, "scientific_review_credit": "0", "phase": source_phase}
        if any(metadata.get(key) != value for key, value in checks.items()):
            raise ValueError("Wrong DOI catalogue metadata")
        yield db, actual, source_phase
    after = catalog.stat()
    if (identity.st_ino, identity.st_dev) != (after.st_ino, after.st_dev):
        raise ValueError("Catalogue replaced during readback")
    if identity.st_size != after.st_size or identity.st_ctime_ns != after.st_ctime_ns:
        raise ValueError("Catalogue changed during readback")


def reference_owners(sidecar, kind):
    owners = {}
    for field in sidecar.get(kind, []):
        for entry in field["refs"]:
            owners.setdefault(entry["pointer"], set()).add(field["pointer"])
    return owners


def attach(db, sidecar):
    fields = reference_owners(sidecar, "fields")
    names = reference_owners(sidecar, "leads")
    observations = []
    for record in sidecar["records"]:
        if not re.fullmatch(r"/(?:0|[1-9][0-9]*)", record["pointer"]):
            raise ValueError("Invalid raw record pointer")
        index = int(record["pointer"][1:])
        strain = db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (index,)).fetchone()
        if strain is None or strain[0] != record["bacdive_id"]:
            raise ValueError("BacDive ID and raw record position do not match")
        query = """SELECT pointer, role, raw_token, normalized_doi, start_char, end_char,
                          reference_pointer FROM doi_occurrences
                   WHERE record_index=? ORDER BY pointer, start_char"""
        version_seen = False
        for row in db.execute(query, (index,)):
            pointer, role, token, normalized, start, end, reference = row
            field_pointers = sorted(fields.get(reference, ()))
            name_pointers = sorted(names.get(reference, ()))
            if role == "record_doi":
                if pointer != record["pointer"] + "/General/doi" or token != record["doi"]:
                    raise ValueError("Version DOI mismatch between sidecar and catalogue")
                version_seen = True
                association = "record_version_identifier"
            elif role == "text_candidate":
                association = "unverified_text_candidate"
            elif field_pointers:
                association = "field_linked_reference"
            elif name_pointers:
                association = "name_lead_reference"
            else:
                association = "record_context_only"
            observations.append({
                "bacdive_id": record["bacdive_id"], "pointer": pointer, "role": role,
                "raw_token": token, "normalized_doi": normalized, "character_span": [start, end],
                "reference_pointer": reference, "field_pointers": field_pointers,
                "name_lead_pointers": name_pointers, "association": association,
            })
        if record["doi"] and not version_seen:
            raise ValueError("Catalogue is missing the sidecar's version DOI")
    return observations


def bind(catalog, receipt, sidecars, phase, output):
    readback = load_artifact_json(receipt.read_bytes())
    digests = readback["sidecar_sha256"]
    accepted = checked_sidecars(readback, set(digests))
    ids = [CANARY_ID] if phase == "canary" else sorted(digests)
    cases = []
    counts = Counter()
    with verified_catalog(catalog, phase) as (db, catalog_sha, catalog_phase):
        for occurrence in ids:
            content = (sidecars / (occurrence.rsplit(":", 1)[1] + ".json")).read_bytes()
            if hashlib.sha256(content).hexdigest() != digests[occurrence]:
                raise ValueError("Accepted sidecar SHA-256 mismatch")
            sidecar = load_artifact_json(content)
            if sidecar["occurrence"]["occurrence_id"] != occurrence or sidecar["raw_sha256"] != RAW_SHA:
                raise ValueError("Wrong occurrence or source in sidecar")
            leads = attach(db, sidecar)
            counts.update(lead["association"] for lead in leads)
            cases.append({"occurrence_id": occurrence, "sidecar_sha256": digests[occurrence],
                          "release_binding": sidecar["release_binding"], "review_status": sidecar["review_status"],
                          "doi_locators": leads})
    bundle = {"phase": phase, "raw_sha256": RAW_SHA, "accepted_sidecars_sha256": accepted,
              "catalog_sha256": catalog_sha, "catalog_phase": catalog_phase,
              "scientific_review_credit": 0, "association_counts": dict(counts), "cases": cases}
    data = (json.dumps(bundle, sort_keys=True, ensure_ascii=False) + "\n").encode()
    save_once(output, data)
    if output.read_bytes() != data:
        raise ValueError("DOI binding bundle readback failed")
    return {"phase": phase, "occurrences": len(cases), "associations": dict(counts),
            "scientific_review_credit": 0, "sha256": hashlib.sha256(data).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--sidecars", required=True, type=Path)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    parser.add_argument("--output", required=True, type=Path)
    print(json.dumps(bind(**vars(parser.parse_args())), sort_keys=True))
