"""Compact partition consumer for the preserved issue321 index, 2026-12-09.

Inputs: an existing verified original index and frozen release/scope/catalogue.
Output: a new private partition report with deduplicated bibliographic payloads.
The original index producer, verifier, receipts and failed report attempt stay
unchanged. No raw scan, rebuild, limit expansion or scientific credit. Issue228.
"""

import argparse
import copy
from collections import Counter
from pathlib import Path

import measure_release_accession_coverage_20261209 as original
from bacdive_citation_json_20261208 import load_artifact_json
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from lookup_release_collection_accession_20261209 import accession_route
from prepare_bacdive_citation_20261208 import save_once

FORMAT = "edgemech-release-accession-coverage/v2-compact"


class Payloads:
    """Content-addressed JSON nodes; each original value retains JSON scalar types."""

    def __init__(self):
        self.nodes = {}
        self.bytes = 0

    def add(self, value):
        raw = original.encoded(value)
        key = original.sha(raw)
        if key in self.nodes:
            if original.encoded(self.nodes[key]) != raw:
                raise ValueError("Conflicting bibliographic payload digest")
        else:
            self.nodes[key] = value
            self.bytes += len(raw) + len(key) + 10
        return key


def compact_route(route, payloads):
    value = copy.deepcopy(route)
    for candidate in value["candidate_records"]:
        for key in ("record_doi_observations", "record_malformed_doi_leads"):
            candidate[key + "_ref"] = payloads.add(candidate.pop(key))
        for field in candidate["matched_collection_fields"]:
            field["field_owner_references_ref"] = payloads.add(field.pop("field_owner_references"))
    return payloads.add(value)


def measure(reader, index, partition):
    if type(partition) is not int or not 0 <= partition < len(reader.census["partitions"]):
        raise ValueError("Invalid partition index")
    part = reader.census["partitions"][partition]
    table, _ = reader.shard(partition)
    counts, resolutions, rows = Counter(), Counter(), []
    payloads, row_bytes = Payloads(), 0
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
        tokens, unsupported = original.endpoints(raw_row["source_row"], reader.census["source"]["header"])
        if unsupported:
            counts["eligible_with_unsupported_strain_endpoint"] += 1
        if not tokens:
            counts["eligible_without_supported_accession"] += 1
            continue
        counts["eligible_with_supported_accession"] += 1
        routes, row_flags = [], set()
        for accession, roles in sorted(tokens.items()):
            route = accession_route(reader.db, original.indexed_records(index, accession), reader.malformed,
                                    accession, roles, direct)
            resolutions[route["resolution"]] += 1
            flags = original.route_flags(route)
            row_flags.update(key for key, value in flags.items() if value)
            if route["resolution"] == "unique_exact_accession":
                row_flags.add("unique_exact_accession")
            routes.append({"collection_token": accession, "endpoint_roles": roles,
                           "route_ref": compact_route(route, payloads), "bibliographic_flags": flags})
        for flag in row_flags:
            counts["eligible_with_" + flag] += 1
        if row_flags & {"field_linked_publication", "record_context_bibliography"}:
            counts["bibliographic_occurrences_with_explicit_overlap" if direct else
                   "additional_distinct_bibliographic_occurrences"] += 1
        output_row = {"ordinal": ordinal, "occurrence_id": explicit["occurrence_id"],
                      "row_sha256": explicit["row_sha256"], "explicit_locators": direct,
                      "unresolved_release_inputs": explicit["unresolved_release_inputs"],
                      "unsupported_strain_endpoint_roles": unsupported, "accession_routes": routes}
        row_bytes += len(original.encoded(output_row))
        if row_bytes + payloads.bytes > original.MAX_REPORT_BYTES // 2:
            raise ValueError("Compact partition exceeds unchanged bounded report budget")
        rows.append(output_row)
    for key in ("excluded_occurrences", "additional_distinct_bibliographic_occurrences",
                "bibliographic_occurrences_with_explicit_overlap"):
        counts.setdefault(key, 0)
    return {"format": FORMAT, "partition": partition, "first_row": part["first_row"],
            "last_row": part["last_row"], "census_partition_sha256": part["sha256"],
            "counts": dict(sorted(counts.items())), "route_counts": dict(sorted(resolutions.items())),
            "bibliographic_provenance": rows, "payloads": payloads.nodes,
            "scientific_review_credit": 0, "production_credit": 0}


def input_bindings(index_sha):
    return {"release_manifest_sha256": original.RELEASE, "edge_member_sha256": original.MEMBER,
            "census_manifest_sha256": original.CENSUS, "scope_manifest_sha256": original.SCOPE,
            "catalog_sha256": original.CATALOG, "catalog_verifier_sha256": original.CATALOG_READBACK,
            "raw_sha256": original.RAW, "index_sha256": index_sha}


def read_index_lineage(args):
    original.applicable_readback(args.index_readback, args.index_readback_sha256, args.index_sha256)
    receipt = load_artifact_json(checked(args.index_readback, args.index_readback_sha256))
    return {"index_readback_sha256": args.index_readback_sha256,
            "index_producer_sha256": receipt["source_producer_sha256"],
            "index_verifier_sha256": receipt["verifier_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "catalog", "verifier-receipt", "index", "index-readback", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("index-sha256", "index-readback-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--partition", type=int, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        raise ValueError("Compact output exists; preserve and inspect")
    lineage = read_index_lineage(args)
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        with original.open_index(args.index, args.index_sha256) as index:
            report = measure(reader, index, args.partition)
    report.update(bindings=input_bindings(args.index_sha256), index_lineage=lineage,
                  producer_sha256=original.sha(Path(__file__).read_bytes()))
    data = original.encoded(report)
    if len(data) > original.MAX_REPORT_BYTES:
        raise ValueError("Compact report exceeds unchanged final output budget")
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Saved compact report differs")
    print(original.sha(data))


if __name__ == "__main__":
    main()
