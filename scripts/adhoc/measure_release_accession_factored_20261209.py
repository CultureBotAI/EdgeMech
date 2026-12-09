"""Losslessly factor repeated issue321 source-reference metadata, 2026-12-09.

Inputs: an existing verified original index and frozen release/scope/catalogue.
Output: a private report and an exclusive bounded diagnostic on failure.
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

FORMAT = "edgemech-release-accession-coverage/v4-factored-references"
RECORD_BINDING = ("record_index", "record_pointer", "bacdive_id", "projection_sha256",
                  "index_binding", "raw_sha256", "catalog_sha256")


class Payloads:
    """Content-addressed JSON nodes; each original value retains JSON scalar types."""

    def __init__(self):
        self.nodes = {}
        self.bytes = 0

    def store(self, kind, value):
        node = {"node_kind": kind, "value": value}
        raw = original.encoded(node)
        key = original.sha(raw)
        if key in self.nodes:
            if original.encoded(self.nodes[key]) != raw:
                raise ValueError("Conflicting bibliographic payload digest")
        else:
            self.nodes[key] = node
            self.bytes += len(raw) + len(key) + 10
        return key

    def add(self, value):
        # Factor exact v3 values only. No normalization, selection or omission.
        route = copy.deepcopy(value)
        records = []
        for candidate in route.pop("candidate_records"):
            locators = [candidate[key + "_source"] for key in
                        ("record_doi_observations", "record_malformed_doi_leads")]
            locators += [field["field_owner_references_source"]
                         for field in candidate["matched_collection_fields"]]
            for locator in locators:
                binding = {key: locator.pop(key) for key in RECORD_BINDING}
                locator["record_binding_ref"] = self.store("record_binding", binding)
            records.append(self.store("candidate_record", candidate))
        route["candidate_record_refs"] = records
        return self.store("accession_route", route)


def reference_route(route, payloads, projections):
    value = copy.deepcopy(route)
    for candidate in value["candidate_records"]:
        index = candidate["record_index"]
        projection = projections[index]
        source = {"record_index": index, "record_pointer": candidate["record_pointer"],
                  "bacdive_id": candidate["bacdive_id"],
                  "projection_sha256": original.sha(original.encoded(projection)),
                  "index_binding": "bindings.index_sha256", "raw_sha256": original.RAW,
                  "catalog_sha256": original.CATALOG}
        for key in ("record_doi_observations", "record_malformed_doi_leads"):
            data = candidate.pop(key)
            candidate[key + "_source"] = dict(source, kind=key, value_count=len(data),
                                               value_sha256=original.sha(original.encoded(data)))
        for field in candidate["matched_collection_fields"]:
            data = field.pop("field_owner_references")
            field["field_owner_references_source"] = dict(
                source, kind="field_owner_references", collection_field_pointer=field["collection_field_pointer"],
                value_count=len(data), value_sha256=original.sha(original.encoded(data)))
    return payloads.add(value)


def measure(reader, index, partition, diagnostic=None):
    diagnostic = {} if diagnostic is None else diagnostic
    if type(partition) is not int or not 0 <= partition < len(reader.census["partitions"]):
        raise ValueError("Invalid partition index")
    part = reader.census["partitions"][partition]
    table, _ = reader.shard(partition)
    counts, resolutions, rows = Counter(), Counter(), []
    payloads, row_bytes = Payloads(), 0
    for raw_row in table.to_pylist():
        ordinal = raw_row["row_number"]
        diagnostic.update(partition=partition, current_ordinal=ordinal,
                          row_bytes=row_bytes, payload_bytes=payloads.bytes,
                          cumulative_limit=original.MAX_REPORT_BYTES // 2)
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
            projections = dict(original.indexed_records(index, accession))
            route = accession_route(reader.db, projections.items(), reader.malformed,
                                    accession, roles, direct)
            resolutions[route["resolution"]] += 1
            flags = original.route_flags(route)
            row_flags.update(key for key, value in flags.items() if value)
            if route["resolution"] == "unique_exact_accession":
                row_flags.add("unique_exact_accession")
            routes.append({"collection_token": accession, "endpoint_roles": roles,
                           "route_ref": reference_route(route, payloads, projections), "bibliographic_flags": flags})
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
        diagnostic.update(row_bytes=row_bytes, payload_bytes=payloads.bytes)
        if row_bytes + payloads.bytes > original.MAX_REPORT_BYTES // 2:
            raise ValueError("Referenced partition exceeds unchanged bounded report budget")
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


def produce(args):
    # A conflicting failure path is an admission refusal, never overwritten.
    if args.out.resolve() == args.failure_receipt.resolve():
        raise ValueError("Report and failure destinations must be distinct")
    if args.failure_receipt.exists() or args.failure_receipt.is_symlink():
        raise ValueError("Failure destination exists; preserve and inspect")
    diagnostic = {"classification": "BOUNDED_PARTITION_FAILURE_NOT_COMPLETION", "complete": False,
                  "stage": "admission",
                  "partition": args.partition, "current_ordinal": None, "row_bytes": 0, "payload_bytes": 0,
                  "cumulative_limit": original.MAX_REPORT_BYTES // 2,
                  "final_limit": original.MAX_REPORT_BYTES, "serialized_bytes": None,
                  "source_producer_sha256": original.sha(Path(__file__).read_bytes()),
                  "scientific_review_credit": 0, "production_credit": 0}
    try:
        if args.out.exists() or args.out.is_symlink():
            raise ValueError("Referenced output exists; preserve and inspect")
        lineage = read_index_lineage(args)
        with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
            with original.open_index(args.index, args.index_sha256) as index:
                diagnostic["stage"] = "measurement"
                report = measure(reader, index, args.partition, diagnostic)
        diagnostic["stage"] = "serialization"
        report.update(bindings=input_bindings(args.index_sha256), index_lineage=lineage,
                      producer_sha256=diagnostic["source_producer_sha256"])
        data = original.encoded(report)
        diagnostic["serialized_bytes"] = len(data)
        if len(data) > original.MAX_REPORT_BYTES:
            raise ValueError("Referenced report exceeds unchanged final output budget")
        diagnostic["stage"] = "save"
        save_once(args.out, data)
        diagnostic["stage"] = "readback"
        if args.out.read_bytes() != data:
            raise ValueError("Saved referenced report differs")
    except Exception as error:
        # No partial counts or bibliography are emitted. Preserve exact current
        # ordinal and budget components, including failures before/after save.
        diagnostic.update(error_type=type(error).__name__, error=str(error)[:512])
        encoded = original.encoded(diagnostic)
        if len(encoded) > 4096:
            raise ValueError("Failure diagnostic exceeded its fixed bound") from error
        save_once(args.failure_receipt, encoded)
        if args.failure_receipt.read_bytes() != encoded:
            raise ValueError("Saved failure diagnostic differs") from error
        raise
    return original.sha(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "catalog", "verifier-receipt", "index", "index-readback", "out", "failure-receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("index-sha256", "index-readback-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--partition", type=int, required=True)
    args = parser.parse_args()
    print(produce(args))


if __name__ == "__main__":
    main()
