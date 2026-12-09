"""Index frozen collection tokens and measure one release partition, issue321/228.

Date: 2026-12-09. Inputs: original BacDive JSON, verified DOI catalogue, release
census and eligibility map. Outputs: a private identifier/reference index and
one aggregate/bibliographic partition report. No source edits or science credit.
The same indexed partition command is the prospective population route.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json
from lookup_release_bacdive_citations_20261209 import (
    CATALOG,
    CATALOG_READBACK,
    CENSUS,
    MEMBER,
    RAW,
    RELEASE,
    SCOPE,
    checked,
    open_lookup,
)
from lookup_release_collection_accession_20261209 import accession_route
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records, raw_accessions

FORMAT = "edgemech-release-accession-index/v1"
MAX_INDEX_BYTES = 128 * 1024 * 1024
MAX_REPORT_BYTES = 128 * 1024 * 1024
GRAPH_TOKEN = re.compile(r"kgmicrobe\.strain:([A-Z][A-Z0-9]*)-([1-9][0-9]*)", re.ASCII)
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE records(record_index INTEGER PRIMARY KEY, projection TEXT NOT NULL);
CREATE TABLE tokens(encoded TEXT NOT NULL, record_index INTEGER NOT NULL,
                    PRIMARY KEY(encoded, record_index)) WITHOUT ROWID;
CREATE INDEX tokens_by_record ON tokens(record_index);
"""


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def project_field(value, keys):
    if isinstance(value, dict):
        return {k: v for k, v in value.items() if k in keys}
    if isinstance(value, list):
        # Preserve list indices and non-object positions without copying prose.
        return [project_field(v, keys) if isinstance(v, dict) else None for v in value]
    return None


def project_record(record):
    strain = record["General"]["BacDive-ID"]
    if type(strain) is not int or strain <= 0:
        raise ValueError("Invalid raw BacDive identifier")
    return {
        "General": {"BacDive-ID": strain},
        "External links": project_field(record.get("External links"),
                                        {"culture collection no.", "@ref"}),
        "Reference": project_field(record.get("Reference"), {"@id", "pubmed", "Pubmed-ID"}),
    }


def producer_slug(token):
    # Both steps of the original producer; alternatives must remain discoverable.
    return token.translate(str.maketrans("", "", '()"')).strip().replace(" ", "-").replace(":", "-")


def populate(db, records):
    db.execute("PRAGMA page_size=4096")
    db.execute(f"PRAGMA max_page_count={MAX_INDEX_BYTES // 4096}")
    db.executescript(SCHEMA)
    count = 0
    for index, record in records:
        if index != count:
            raise ValueError("Raw records are not contiguous original positions")
        count += 1
        projection = project_record(record)
        slugs = {producer_slug(token.strip()) for _, field, _ in raw_accessions(record, index)
                 for token in field.split(",") if token.strip()}
        if slugs:
            db.execute("INSERT INTO records VALUES (?,?)", (index, encoded(projection).decode()))
            db.executemany("INSERT INTO tokens VALUES (?,?)", ((s, index) for s in sorted(slugs)))
    metadata = {"format": FORMAT, "raw_sha256": RAW, "catalog_sha256": CATALOG,
                "catalog_verifier_sha256": CATALOG_READBACK, "raw_record_count": str(count),
                "producer_sha256": sha(Path(__file__).read_bytes())}
    db.executemany("INSERT INTO metadata VALUES (?,?)", sorted(metadata.items()))
    db.commit()
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Accession index failed SQLite integrity check")
    return metadata


def build(raw, output):
    if output.exists() or output.is_symlink():
        raise ValueError("Index destination exists; reuse its checked receipt, do not rebuild")
    with closing(sqlite3.connect(":memory:")) as db:
        metadata = populate(db, iter_records(raw))
        data = db.serialize()
    save_once(output, data)
    if output.read_bytes() != data:
        raise ValueError("Index saved bytes differ")
    return {"index_sha256": sha(data), "index_bytes": len(data), "metadata": metadata,
            "scientific_review_credit": 0}


@contextmanager
def open_index(path, expected):
    data = checked(path, expected)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        db.execute("PRAGMA query_only=ON")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        if (metadata.get("format"), metadata.get("raw_sha256"),
                metadata.get("catalog_sha256"), metadata.get("catalog_verifier_sha256")) != (
                FORMAT, RAW, CATALOG, CATALOG_READBACK):
            raise ValueError("Index source/catalogue binding mismatch")
        if metadata.get("producer_sha256") != sha(Path(__file__).read_bytes()):
            raise ValueError("Index producer differs from current source; retain historical bindings")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Unreadable accession index")
        yield db


def indexed_records(db, accession):
    return [(i, load_artifact_json(value)) for i, value in db.execute(
        "SELECT r.record_index,r.projection FROM records r JOIN tokens t "
        "ON t.record_index=r.record_index WHERE t.encoded=? ORDER BY r.record_index",
        (accession.replace(" ", "-"),))]


def applicable_readback(path, expected, index_sha):
    receipt = load_artifact_json(checked(path, expected))
    verifier = Path(__file__).with_name("verify_release_accession_coverage_20261209.py")
    if (receipt.get("verification"), receipt.get("mode"), receipt.get("index_sha256"),
            receipt.get("raw_sha256"), receipt.get("source_producer_sha256"),
            receipt.get("verifier_sha256")) != (
            "passed", "index", index_sha, RAW, sha(Path(__file__).read_bytes()), sha(verifier.read_bytes())):
        raise ValueError("Independent index readback does not bind this input and source")


def endpoints(raw, header):
    fields = raw.decode().removesuffix("\n").removesuffix("\r").split("\t")
    if len(fields) != len(header):
        raise ValueError("Malformed release source row")
    found, unsupported = {}, []
    for role in ("subject", "object"):
        value = fields[header.index(role)]
        match = GRAPH_TOKEN.fullmatch(value)
        if match:
            token = " ".join(match.groups())
            if len(token) > 3:
                found.setdefault(token, []).append(role)
                continue
        if value.startswith("kgmicrobe.strain:") and not value.startswith("kgmicrobe.strain:bacdive_"):
            unsupported.append(role)
    return found, unsupported


def route_flags(route):
    flags = {"field_linked_publication": False, "record_context_bibliography": False,
             "unresolved_field_reference": False, "ambiguous_field_reference": False,
             "missing_field_reference": False}
    if route["resolution"] != "unique_exact_accession":
        return flags
    candidate = route["candidate_records"][0]
    flags["record_context_bibliography"] = any(
        row["role"] in {"reference_doi", "bibliography_doi"}
        for row in candidate["record_doi_observations"])
    for field in candidate["matched_collection_fields"]:
        if not field["field_owner_references"]:
            flags["missing_field_reference"] = True
        for link in field["field_owner_references"]:
            flags["unresolved_field_reference"] |= link["resolution"] == "unresolved_reference"
            flags["ambiguous_field_reference"] |= link["resolution"] == "ambiguous_reference"
            if link["resolution"] == "unique_reference":
                entry = link["reference_candidates"][0]
                flags["field_linked_publication"] |= bool(entry["literal_reference_dois"] or entry["pmid"])
    return flags


def measure(reader, index, partition):
    if type(partition) is not int or not 0 <= partition < len(reader.census["partitions"]):
        raise ValueError("Invalid partition index")
    part = reader.census["partitions"][partition]
    table, _ = reader.shard(partition)
    counts, rows, resolutions, encoded_rows = Counter(), [], Counter(), 0
    for raw_row in table.to_pylist():
        ordinal = raw_row["row_number"]
        explicit = reader.lookup(ordinal, raw_row["occurrence_id"])
        counts["input_occurrences"] += 1
        if explicit["scope_disposition"] != "eligible":
            counts["excluded_occurrences"] += 1
            continue
        counts["eligible_occurrences"] += 1
        direct = explicit["release_locators"]
        counts["eligible_with_explicit_locator" if direct else "eligible_without_explicit_locator"] += 1
        tokens, unsupported = endpoints(raw_row["source_row"], reader.census["source"]["header"])
        if unsupported:
            counts["eligible_with_unsupported_strain_endpoint"] += 1
        if not tokens:
            counts["eligible_without_supported_accession"] += 1
            continue
        counts["eligible_with_supported_accession"] += 1
        routes, row_flags = [], Counter()
        for accession, roles in sorted(tokens.items()):
            route = accession_route(reader.db, indexed_records(index, accession), reader.malformed,
                                    accession, roles, direct)
            resolutions[route["resolution"]] += 1
            flags = route_flags(route)
            row_flags.update(k for k, value in flags.items() if value)
            row_flags["unique_exact_accession"] += route["resolution"] == "unique_exact_accession"
            routes.append({"collection_token": accession, "endpoint_roles": roles,
                           "route": route, "bibliographic_flags": flags})
        for flag in row_flags:
            if row_flags[flag]:
                counts["eligible_with_" + flag] += 1
        bibliography = bool(row_flags["field_linked_publication"] or row_flags["record_context_bibliography"])
        if bibliography:
            counts["additional_distinct_bibliographic_occurrences" if not direct else
                   "bibliographic_occurrences_with_explicit_overlap"] += 1
        output_row = {"ordinal": ordinal, "occurrence_id": explicit["occurrence_id"],
                      "row_sha256": explicit["row_sha256"], "explicit_locators": direct,
                      "unresolved_release_inputs": explicit["unresolved_release_inputs"],
                      "unsupported_strain_endpoint_roles": unsupported, "accession_routes": routes}
        encoded_rows += len(encoded(output_row))
        if encoded_rows > MAX_REPORT_BYTES // 2:
            raise ValueError("Partition provenance exceeds bounded report budget; preserve refusal")
        rows.append(output_row)
    # Explicit zeros are part of the output contract, not omitted Counter fields.
    for key in ("excluded_occurrences", "additional_distinct_bibliographic_occurrences",
                "bibliographic_occurrences_with_explicit_overlap"):
        counts.setdefault(key, 0)
    return {"format": "edgemech-release-accession-coverage/v1", "partition": partition,
            "first_row": part["first_row"], "last_row": part["last_row"],
            "census_partition_sha256": part["sha256"], "counts": dict(sorted(counts.items())),
            "route_counts": dict(sorted(resolutions.items())), "bibliographic_provenance": rows,
            "scientific_review_credit": 0, "production_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("index")
    for arg in ("raw", "out", "receipt"):
        build_parser.add_argument("--" + arg, type=Path, required=True)
    measure_parser = sub.add_parser("partition")
    for arg in ("census", "scope", "catalog", "verifier-receipt", "index", "index-readback", "out"):
        measure_parser.add_argument("--" + arg, type=Path, required=True)
    measure_parser.add_argument("--index-sha256", required=True)
    measure_parser.add_argument("--index-readback-sha256", required=True)
    measure_parser.add_argument("--partition", type=int, required=True)
    args = parser.parse_args()
    if args.command == "index":
        report = build(args.raw, args.out)
        destination = args.receipt
    else:
        applicable_readback(args.index_readback, args.index_readback_sha256, args.index_sha256)
        with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
            with open_index(args.index, args.index_sha256) as index:
                report = measure(reader, index, args.partition)
        report["bindings"] = {"release_manifest_sha256": RELEASE, "edge_member_sha256": MEMBER,
                              "census_manifest_sha256": CENSUS, "scope_manifest_sha256": SCOPE,
                              "catalog_sha256": CATALOG, "catalog_verifier_sha256": CATALOG_READBACK,
                              "raw_sha256": RAW, "index_sha256": args.index_sha256}
        destination = args.out
    report["producer_sha256"] = sha(Path(__file__).read_bytes())
    data = encoded(report)
    if len(data) > MAX_REPORT_BYTES:
        raise ValueError("Encoded report exceeds bounded output budget")
    save_once(destination, data)
    if destination.read_bytes() != data:
        raise ValueError("Persisted report differs")
    print(sha(data))


if __name__ == "__main__":
    main()
