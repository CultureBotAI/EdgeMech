"""Independent saved-index/partition readback, EdgeMech321/228, 2026-12-09.

The index check scans original bytes once using the pinned streaming reader,
reconstructs identifier/reference projections and both normalization steps, and
checks every stored index row. The partition check independently reselects the
authenticated release rows and replays the established PR329 accession reader.
The completed KACC pilot is a retained comparison input; it is never rewritten.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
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
from verify_bacdive_citation_sidecars_20261208 import iter_records

PILOT_SHA = "77c2a1f51bc13e0a6d0698dd143f450d4bec3a3214f56b86e797a77a02ea0f41"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def selected_fields(value, permitted):
    if type(value) is dict:
        return {key: value[key] for key in permitted if key in value}
    if type(value) is list:
        return [selected_fields(item, permitted) if type(item) is dict else None for item in value]
    return None


def source_projection(record):
    return {"General": {"BacDive-ID": record["General"]["BacDive-ID"]},
            "External links": selected_fields(record.get("External links"),
                                              ("culture collection no.", "@ref")),
            "Reference": selected_fields(record.get("Reference"), ("@id", "pubmed", "Pubmed-ID"))}


def source_codes(record):
    external = record.get("External links")
    items = [external] if type(external) is dict else external if type(external) is list else []
    codes = set()
    for item in items:
        value = item.get("culture collection no.") if type(item) is dict else None
        if type(value) is str:
            for segment in value.split(","):
                token = segment.strip()
                if token:
                    cleaned = re.sub(r'[()"]', "", token).strip()
                    codes.add(re.sub("[ :]", "-", cleaned))
    return codes


def verify_index(db, raw):
    count = retained = tokens = 0
    for position, record in iter_records(raw):
        require(position == count, "Original record positions drifted")
        count += 1
        codes = source_codes(record)
        row = db.execute("SELECT projection FROM records WHERE record_index=?", (position,)).fetchall()
        actual_codes = {r[0] for r in db.execute("SELECT encoded FROM tokens WHERE record_index=?", (position,))}
        require(actual_codes == codes, "Index token omission, addition or normalization drift")
        if codes:
            retained += 1
            tokens += len(codes)
            require(len(row) == 1 and same(load_artifact_json(row[0][0]), source_projection(record)),
                    "Index projection changed raw identifiers, positions or reference types")
        else:
            require(not row, "Index unexpectedly retained a record with no collection tokens")
    require(db.execute("SELECT COUNT(*) FROM records").fetchone()[0] == retained, "Extra index record")
    require(db.execute("SELECT COUNT(*) FROM tokens").fetchone()[0] == tokens, "Extra index token")
    return {"raw_records": count, "retained_identifier_records": retained, "encoded_record_pairs": tokens}


def selected_tokens(source, header):
    cells = source.decode().rstrip("\r\n").split("\t")
    require(len(cells) == len(header), "Original release row shape differs")
    tokens, unsupported = {}, []
    for role in ("subject", "object"):
        curie = cells[header.index(role)]
        match = re.fullmatch(r"kgmicrobe\.strain:([A-Z][A-Z0-9]*)-([1-9][0-9]*)", curie, flags=re.ASCII)
        if match and len(" ".join(match.groups())) > 3:
            tokens.setdefault(" ".join(match.groups()), []).append(role)
        elif curie.startswith("kgmicrobe.strain:") and not curie.startswith("kgmicrobe.strain:bacdive_"):
            unsupported.append(role)
    return tokens, unsupported


def verify_partition(reader, db, report, pilot):
    require(set(report) == {"format", "partition", "first_row", "last_row", "census_partition_sha256",
                           "counts", "route_counts", "bibliographic_provenance", "scientific_review_credit",
                           "production_credit", "bindings", "producer_sha256"}, "Unexpected report fields")
    partition = report["partition"]
    require(type(partition) is int and 0 <= partition < len(reader.census["partitions"]), "Bad partition")
    part = reader.census["partitions"][partition]
    require((report["first_row"], report["last_row"], report["census_partition_sha256"])
            == (part["first_row"], part["last_row"], part["sha256"]), "Partition source binding differs")
    saved = report["bibliographic_provenance"]
    require(type(saved) is list, "Provenance is not an ordered array")
    counts, resolutions, offset, saw_control = Counter(), Counter(), 0, False
    for row in reader.shard(partition)[0].to_pylist():
        counts["input_occurrences"] += 1
        explicit = reader.lookup(row["row_number"], row["occurrence_id"])
        if explicit["scope_disposition"] != "eligible":
            counts["excluded_occurrences"] += 1
            continue
        counts["eligible_occurrences"] += 1
        direct = explicit["release_locators"]
        counts["eligible_with_explicit_locator" if direct else "eligible_without_explicit_locator"] += 1
        tokens, unsupported = selected_tokens(row["source_row"], reader.census["source"]["header"])
        if unsupported:
            counts["eligible_with_unsupported_strain_endpoint"] += 1
        if not tokens:
            counts["eligible_without_supported_accession"] += 1
            continue
        counts["eligible_with_supported_accession"] += 1
        require(offset < len(saved), "Missing release occurrence")
        observed = saved[offset]
        offset += 1
        expected_identity = {"ordinal": row["row_number"], "occurrence_id": explicit["occurrence_id"],
                             "row_sha256": explicit["row_sha256"], "explicit_locators": direct,
                             "unresolved_release_inputs": explicit["unresolved_release_inputs"],
                             "unsupported_strain_endpoint_roles": unsupported}
        require(set(observed) == {*expected_identity, "accession_routes"}, "Unexpected saved occurrence fields")
        require(same({k: observed[k] for k in expected_identity}, expected_identity), "Occurrence identity differs")
        require(len(observed["accession_routes"]) == len(tokens), "Missing/extra endpoint route")
        row_flags = set()
        for route_row, (token, roles) in zip(observed["accession_routes"], sorted(tokens.items()), strict=True):
            records = [(i, load_artifact_json(projection)) for i, projection in db.execute(
                "SELECT r.record_index,r.projection FROM records r JOIN tokens t "
                "ON t.record_index=r.record_index WHERE t.encoded=? ORDER BY r.record_index",
                (token.replace(" ", "-"),))]
            route = accession_route(reader.db, records, reader.malformed, token, roles, direct)
            require(set(route_row) == {"collection_token", "endpoint_roles", "route", "bibliographic_flags"},
                    "Unexpected route fields")
            require((route_row["collection_token"], route_row["endpoint_roles"]) == (token, roles)
                    and same(route_row["route"], route), "Saved route differs from source-bound reader")
            resolutions[route["resolution"]] += 1
            flags = dict.fromkeys(("field_linked_publication", "record_context_bibliography",
                                  "unresolved_field_reference", "ambiguous_field_reference",
                                  "missing_field_reference"), False)
            if route["resolution"] == "unique_exact_accession":
                row_flags.add("unique_exact_accession")
                candidate = route["candidate_records"][0]
                flags["record_context_bibliography"] = any(
                    r["role"] in ("reference_doi", "bibliography_doi") for r in candidate["record_doi_observations"])
                for field in candidate["matched_collection_fields"]:
                    if not field["field_owner_references"]:
                        flags["missing_field_reference"] = True
                    for link in field["field_owner_references"]:
                        if link["resolution"] == "unique_reference":
                            ref = link["reference_candidates"][0]
                            flags["field_linked_publication"] |= bool(ref["pmid"] or ref["literal_reference_dois"])
                        elif link["resolution"] == "unresolved_reference":
                            flags["unresolved_field_reference"] = True
                        elif link["resolution"] == "ambiguous_reference":
                            flags["ambiguous_field_reference"] = True
                row_flags.update(k for k, value in flags.items() if value)
            require(same(route_row["bibliographic_flags"], flags), "Bibliographic extent was widened")
            if row["row_number"] == 3019806 and token == "KACC 16954":
                require(same(route, pilot["accession_route"]) and same(explicit, pilot["frozen_release_lookup"]),
                        "Indexed path differs from the retained independently read-back KACC pilot")
                saw_control = True
        for flag in row_flags:
            counts["eligible_with_" + flag] += 1
        if row_flags & {"field_linked_publication", "record_context_bibliography"}:
            counts["bibliographic_occurrences_with_explicit_overlap" if direct else
                   "additional_distinct_bibliographic_occurrences"] += 1
    require(offset == len(saved), "Extra saved release occurrences")
    for key in ("excluded_occurrences", "additional_distinct_bibliographic_occurrences",
                "bibliographic_occurrences_with_explicit_overlap"):
        counts.setdefault(key, 0)
    require(same(report["counts"], dict(counts)) and same(report["route_counts"], dict(resolutions)),
            "Saved union counts differ from independent per-occurrence counting")
    if part["first_row"] <= 3019806 <= part["last_row"]:
        require(saw_control, "KACC control omitted from its original partition")
    require(type(report["scientific_review_credit"]) is int and report["scientific_review_credit"] == 0
            and type(report["production_credit"]) is int and report["production_credit"] == 0, "Invalid credit")
    return {"partition": partition, "counts": dict(counts), "route_counts": dict(resolutions),
            "saved_occurrences_replayed": offset, "retained_kacc_control_compared": saw_control}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("index", "partition"))
    for name in ("index", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--index-sha256", required=True)
    for name in ("raw", "report", "pilot", "census", "scope", "catalog", "verifier-receipt", "index-readback"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--index-readback-sha256")
    args = parser.parse_args()
    data = checked(args.index, args.index_sha256)
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(data)
        db.execute("PRAGMA query_only=ON")
        metadata = dict(db.execute("SELECT key,value FROM metadata"))
        source_sha = digest(Path(__file__).with_name("measure_release_accession_coverage_20261209.py").read_bytes())
        require(metadata.get("format") == "edgemech-release-accession-index/v1"
                and metadata.get("raw_sha256") == RAW and metadata.get("catalog_sha256") == CATALOG
                and metadata.get("catalog_verifier_sha256") == CATALOG_READBACK
                and metadata.get("producer_sha256") == source_sha, "Index identity differs")
        if args.mode == "index":
            result = verify_index(db, args.raw)
            require(str(result["raw_records"]) == metadata["raw_record_count"], "Record total differs")
        else:
            previous = load_artifact_json(checked(args.index_readback, args.index_readback_sha256))
            require(previous["verification"] == "passed" and previous["mode"] == "index"
                    and previous["index_sha256"] == args.index_sha256
                    and previous["source_producer_sha256"] == source_sha
                    and previous["verifier_sha256"] == digest(Path(__file__).read_bytes()),
                    "Index readback is not applicable")
            report_bytes = args.report.read_bytes()
            report = load_artifact_json(report_bytes)
            require(report["format"] == "edgemech-release-accession-coverage/v1"
                    and report["producer_sha256"] == source_sha, "Report protocol/producer differs")
            require(same(report["bindings"], {"release_manifest_sha256": RELEASE, "edge_member_sha256": MEMBER,
                "census_manifest_sha256": CENSUS, "scope_manifest_sha256": SCOPE, "catalog_sha256": CATALOG,
                "catalog_verifier_sha256": CATALOG_READBACK, "raw_sha256": RAW,
                "index_sha256": args.index_sha256}), "Report input bindings differ")
            pilot = load_artifact_json(checked(args.pilot, PILOT_SHA))
            with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
                result = verify_partition(reader, db, report, pilot)
            result["report_sha256"] = digest(report_bytes)
    result.update(verification="passed", mode=args.mode, index_sha256=args.index_sha256,
                  raw_sha256=RAW, source_producer_sha256=source_sha,
                  verifier_sha256=digest(Path(__file__).read_bytes()), scientific_review_credit=0,
                  production_credit=0)
    raw = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.receipt, raw)
    require(args.receipt.read_bytes() == raw, "Saved readback differs")
    print(digest(raw))


if __name__ == "__main__":
    main()
