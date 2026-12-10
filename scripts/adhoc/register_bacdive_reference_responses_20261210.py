"""Register actual bibliographic SPARQL responses locally after a verified pilot (2026-12-10)."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from bacdive_private_report_20261210 import publish
from resolve_current_bacdive_reference_ids_20261210 import (
    COHORT,
    ENDPOINT,
    PILOT,
    encode,
    query_bytes,
    reopen,
    sha,
)


def verified_registration(entry, part, store):
    obj, rec = entry["object_sha256"], entry["record_sha256"]
    if (
        obj != part["response_sha256"]
        or entry["size_bytes"] != part["response_bytes"]
        or not re.fullmatch(r"[0-9a-f]{64}", rec)
    ):
        raise ValueError("Acquisition receipt differs from the enrolled bytes")
    stored = (store / "objects" / "sha256" / obj[:2] / obj).read_bytes()
    canonical = (store / "records" / (rec + ".json")).read_bytes()
    if len(stored) != part["response_bytes"] or sha(stored) != obj or sha(canonical) != rec:
        raise ValueError("Expected original source object and canonical record")
    identifier = "source:bacdive:reference-query-" + part["request_sha256"] + "-srj"
    record = json.loads(canonical)
    expected = {
        "object_sha256": obj,
        "size_bytes": len(stored),
        "identifiers": [identifier],
        "kind": "artifact",
        "media_type": "application/sparql-results+json",
        "source_url": ENDPOINT,
        "rights": "open-access",
        "license": "CC BY 4.0",
        "acquired_at": part["finished_utc"],
        "provenance": source_provenance(part),
    }
    if any(record.get(key) != value for key, value in expected.items()):
        raise ValueError("Canonical record does not bind the enrolled query and source response")
    return {
        "identifier": identifier,
        "record_sha256": rec,
        "object_sha256": obj,
        "bytes": part["response_bytes"],
        "request_sha256": part["request_sha256"],
        "retrieved_at": part["finished_utc"],
    }


def source_provenance(part):
    return {
        "provider": "Leibniz Institute DSMZ",
        "dataset": "BacDive knowledge graph",
        "dataset_version": "",
        "retrieved_at": part["finished_utc"],
        "source_modified_at": None,
        "request": {
            "method": "GET",
            "parameters": {
                "id": ",".join(part["ids"]),
                "format": "application/sparql-results+json",
                "query": part["request_sha256"],
            },
            "body_sha256": None,
            "summary": "Current bibliographic identifiers for designated BacDive reference IRIs",
        },
    }


def register(part, cache, store, tool):
    query = query_bytes(part["ids"])
    folder = cache / "responses" / part["request_sha256"]
    actual, _ = reopen(cache / "responses", query, part["ids"])
    if actual != part:
        raise ValueError("Unexpected on-disk query and source metadata")
    prov = folder / "provenance.json"
    publish(prov, encode(source_provenance(part)), allow_identical=True)
    result = folder / "registration.json"
    if not result.exists():
        cmd = [
            str(tool),
            "ingest-artifact",
            str(folder / "response.srj"),
            "--defer",
            "--id",
            "source:bacdive:reference-query-" + sha(query) + "-srj",
            "--source-url",
            ENDPOINT,
            "--media-type",
            "application/sparql-results+json",
            "--rights",
            "open-access",
            "--license",
            "CC BY 4.0",
            "--acquired-at",
            part["finished_utc"],
            "--title",
            "BacDive reference metadata query",
            "--provenance-file",
            str(prov),
        ]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode not in {0, 2}:
            raise ValueError(
                f"Local library registration failed with exit {proc.returncode}: {proc.stderr.decode()[:800]}"
            )
        entry = json.loads(proc.stdout)
        if entry.get("reason") != "deferred" and proc.returncode == 2:
            raise ValueError("Library returned an unexpected reason for pending registration")
        verified_registration(entry, part, store)
        publish(result, encode(entry))
    return verified_registration(json.loads(result.read_bytes()), part, store)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["lookup", "cache", "store", "literature", "out"]:
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--lookup-sha256", required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    raw = args.lookup.read_bytes()
    lookup = json.loads(raw)
    if (
        sha(raw) != args.lookup_sha256
        or lookup["cohort_sha256"] != COHORT
        or lookup["endpoint"] != ENDPOINT
    ):
        raise ValueError("Unexpected acquisition register")
    parts = lookup["parts"]
    if not parts or parts[0]["ids"] != [PILOT] or (args.verified_pilot is None and len(parts) != 1):
        raise ValueError("Expected the independently qualified single reference first")
    ids = [i for p in parts for i in p["ids"]]
    if len(ids) != len(set(ids)) or set(ids) != set(lookup["references"]):
        raise ValueError("Lookup parts are incomplete or overlap")
    first = register(parts[0], args.cache, args.store, args.literature)
    if args.verified_pilot:
        if len(ids) != 3527 or json.loads(args.verified_pilot.read_bytes())["registrations"] != [
            first
        ]:
            raise ValueError("Registered pilot differs from first full source")
    registered = [first]
    for part in parts[1:]:
        registered.append(register(part, args.cache, args.store, args.literature))
    publish(
        args.out,
        encode(
            {
                "lookup_sha256": sha(raw),
                "registrations": registered,
                "source_ids": len(ids),
                "local_only": True,
            }
        ),
        allow_identical=True,
    )


if __name__ == "__main__":
    main()
