"""Reconstruct exact v3 nodes then original issue321 routes, 2026-12-09.

Inputs are the compact report, original verified index/readback, release inputs
and retained KACC pilot. Output is a separate private readback receipt. Expand
one route at a time; preserve the old index producer/verifier lineage. No raw
scan, index rebuild, science credit or change to the original failed attempt.
"""

import argparse
import copy
import json
from collections import Counter
from pathlib import Path

import measure_release_accession_coverage_20261209 as original
from bacdive_citation_json_20261208 import load_artifact_json
from lookup_release_bacdive_citations_20261209 import checked, open_lookup, record_citations
from lookup_release_collection_accession_20261209 import accession_route, reference_links
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import raw_accessions
from verify_release_accession_coverage_20261209 import PILOT_SHA, require, same, selected_tokens


def resolve_source(locator, kind, candidate, reader, index, field_pointer=None):
    fields = {"kind", "record_index", "record_pointer", "bacdive_id", "projection_sha256", "index_binding",
              "raw_sha256", "catalog_sha256", "value_count", "value_sha256"}
    if kind == "field_owner_references":
        fields.add("collection_field_pointer")
    require(type(locator) is dict and set(locator) == fields, "Unexpected source locator fields")
    require(locator["kind"] == kind and locator["index_binding"] == "bindings.index_sha256"
            and locator["raw_sha256"] == original.RAW and locator["catalog_sha256"] == original.CATALOG,
            "Wrong typed source binding")
    number, strain = locator["record_index"], locator["bacdive_id"]
    require(type(number) is int and number >= 0 and type(strain) is int and strain > 0,
            "Wrong source record scalar types")
    require(same([number, strain, locator["record_pointer"]],
                 [candidate["record_index"], candidate["bacdive_id"], candidate["record_pointer"]])
            and locator["record_pointer"] == f"/{number}", "Source record pointer differs")
    records = index.execute("SELECT projection FROM records WHERE record_index=?", (number,)).fetchall()
    require(len(records) == 1, "Missing or duplicate source projection")
    projection = load_artifact_json(records[0][0])
    require(original.sha(original.encoded(projection)) == locator["projection_sha256"]
            and type(projection["General"]["BacDive-ID"]) is int
            and projection["General"]["BacDive-ID"] == strain, "Projection content or identity differs")
    citations = record_citations(reader.db, number, reader.malformed.get((number, strain), []))
    if kind == "record_doi_observations":
        data = citations["doi_occurrences"]
    elif kind == "record_malformed_doi_leads":
        data = citations["malformed_source_doi_leads"]
    else:
        require(locator["collection_field_pointer"] == field_pointer, "Wrong source owner field pointer")
        fields_found = [(ptr, owner) for ptr, _, owner in raw_accessions(projection, number)
                        if ptr == field_pointer]
        require(len(fields_found) == 1, "Missing or ambiguous source owner field")
        pointer, owner = fields_found[0]
        data = reference_links(number, projection, pointer.rsplit("/", 1)[0], owner, citations)
    require(type(locator["value_count"]) is int and locator["value_count"] == len(data)
            and locator["value_sha256"] == original.sha(original.encoded(data)), "Resolved source content differs")
    return data


def reopen_v3_route(reference, payloads, used):
    def node(key, kind):
        require(type(key) is str and key in payloads, "Missing bibliographic reference")
        content = payloads[key]
        require(type(content) is dict and set(content) == {"node_kind", "value"}
                and content["node_kind"] == kind and type(content["value"]) is dict, "Wrong typed node")
        require(original.sha(original.encoded(content)) == key, "Changed bibliographic payload")
        used.add(key)
        return copy.deepcopy(content["value"])

    result = node(reference, "accession_route")
    require("candidate_records" not in result and type(result.get("candidate_record_refs")) is list,
            "Mixed or missing factored candidate records")
    records = []
    for ref in result.pop("candidate_record_refs"):
        record = node(ref, "candidate_record")
        require(type(record.get("matched_collection_fields")) is list, "Missing source field list")
        require(all(type(field) is dict for field in record["matched_collection_fields"]), "Malformed source field")
        locators = [record.get(key + "_source") for key in
                    ("record_doi_observations", "record_malformed_doi_leads")]
        locators += [field.get("field_owner_references_source") for field in record["matched_collection_fields"]]
        for locator in locators:
            require(type(locator) is dict and "record_binding_ref" in locator, "Missing typed source binding")
            binding = node(locator.pop("record_binding_ref"), "record_binding")
            require(set(binding) == {"record_index", "record_pointer", "bacdive_id", "projection_sha256",
                                     "index_binding", "raw_sha256", "catalog_sha256"}
                    and not (set(binding) & set(locator)), "Mixed or incomplete source binding")
            locator.update(binding)
        records.append(record)
    result["candidate_records"] = records
    return result


def reopen_route(reference, payloads, used, reader, index):
    result = reopen_v3_route(reference, payloads, used)
    for record in result["candidate_records"]:
        for field in ("record_doi_observations", "record_malformed_doi_leads"):
            require(field not in record, "Mixed inline/referenced record bibliography")
            record[field] = resolve_source(record.pop(field + "_source"), field, record, reader, index)
        for match in record["matched_collection_fields"]:
            require("field_owner_references" not in match, "Mixed inline/referenced owner links")
            match["field_owner_references"] = resolve_source(match.pop("field_owner_references_source"),
                "field_owner_references", record, reader, index, match["collection_field_pointer"])
    return result


def verify_partition(reader, db, report, pilot):
    require(set(report) == {"format", "partition", "first_row", "last_row", "census_partition_sha256",
                           "counts", "route_counts", "bibliographic_provenance", "payloads",
                           "scientific_review_credit", "production_credit", "bindings",
                           "index_lineage", "producer_sha256"}, "Unexpected compact report fields")
    require(report["format"] == "edgemech-release-accession-coverage/v4-factored-references", "Wrong factored format")
    partition = report["partition"]
    require(type(partition) is int and 0 <= partition < len(reader.census["partitions"]), "Bad partition")
    part = reader.census["partitions"][partition]
    require((report["first_row"], report["last_row"], report["census_partition_sha256"])
            == (part["first_row"], part["last_row"], part["sha256"]), "Partition source binding differs")
    saved, payloads, used = report["bibliographic_provenance"], report["payloads"], set()
    require(type(saved) is list and type(payloads) is dict, "Malformed compact containers")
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
        require(set(observed) == {*expected_identity, "accession_routes"}, "Unexpected occurrence fields")
        require(same({k: observed[k] for k in expected_identity}, expected_identity), "Occurrence identity differs")
        require(len(observed["accession_routes"]) == len(tokens), "Missing/extra endpoint route")
        row_flags = set()
        for route_row, (token, roles) in zip(observed["accession_routes"], sorted(tokens.items()), strict=True):
            records = [(i, load_artifact_json(projection)) for i, projection in db.execute(
                "SELECT r.record_index,r.projection FROM records r JOIN tokens t "
                "ON t.record_index=r.record_index WHERE t.encoded=? ORDER BY r.record_index",
                (token.replace(" ", "-"),))]
            expected_route = accession_route(reader.db, records, reader.malformed, token, roles, direct)
            require(set(route_row) == {"collection_token", "endpoint_roles", "route_ref", "bibliographic_flags"},
                    "Unexpected route fields")
            actual_route = reopen_route(route_row["route_ref"], payloads, used, reader, db)
            require((route_row["collection_token"], route_row["endpoint_roles"]) == (token, roles)
                    and same(actual_route, expected_route), "Expanded route differs from original source-bound route")
            resolutions[expected_route["resolution"]] += 1
            flags = dict.fromkeys(("field_linked_publication", "record_context_bibliography",
                                  "unresolved_field_reference", "ambiguous_field_reference",
                                  "missing_field_reference"), False)
            if expected_route["resolution"] == "unique_exact_accession":
                row_flags.add("unique_exact_accession")
                candidate = expected_route["candidate_records"][0]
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
                require(same(expected_route, pilot["accession_route"])
                        and same(explicit, pilot["frozen_release_lookup"]),
                        "Compact path differs from retained KACC pilot")
                saw_control = True
        for flag in row_flags:
            counts["eligible_with_" + flag] += 1
        if row_flags & {"field_linked_publication", "record_context_bibliography"}:
            counts["bibliographic_occurrences_with_explicit_overlap" if direct else
                   "additional_distinct_bibliographic_occurrences"] += 1
    require(offset == len(saved), "Extra saved release occurrences")
    require(used == set(payloads), "Unreferenced bibliographic payloads")
    for key in ("excluded_occurrences", "additional_distinct_bibliographic_occurrences",
                "bibliographic_occurrences_with_explicit_overlap"):
        counts.setdefault(key, 0)
    require(same(report["counts"], dict(counts)) and same(report["route_counts"], dict(resolutions)),
            "Saved union counts differ from independent occurrence counting")
    if part["first_row"] <= 3019806 <= part["last_row"]:
        require(saw_control, "KACC control omitted from its original partition")
    require(type(report["scientific_review_credit"]) is int and report["scientific_review_credit"] == 0
            and type(report["production_credit"]) is int and report["production_credit"] == 0, "Invalid credit")
    return {"partition": partition, "counts": dict(counts), "route_counts": dict(resolutions),
            "saved_occurrences_replayed": offset, "unique_payloads_replayed": len(used),
            "retained_kacc_control_compared": saw_control}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "catalog", "verifier-receipt", "index", "index-readback", "report", "pilot", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("index-sha256", "index-readback-sha256"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    original.applicable_readback(args.index_readback, args.index_readback_sha256, args.index_sha256)
    index_proof = load_artifact_json(checked(args.index_readback, args.index_readback_sha256))
    report_bytes = args.report.read_bytes()
    require(len(report_bytes) <= original.MAX_REPORT_BYTES, "Report exceeds unchanged size cap")
    report = load_artifact_json(report_bytes)
    writer = Path(__file__).with_name("measure_release_accession_factored_20261209.py")
    require(report["producer_sha256"] == original.sha(writer.read_bytes()), "Compact producer differs")
    require(same(report["index_lineage"], {"index_readback_sha256": args.index_readback_sha256,
                "index_producer_sha256": index_proof["source_producer_sha256"],
                "index_verifier_sha256": index_proof["verifier_sha256"]}), "Original index lineage differs")
    require(same(report["bindings"], {"release_manifest_sha256": original.RELEASE,
        "edge_member_sha256": original.MEMBER, "census_manifest_sha256": original.CENSUS,
        "scope_manifest_sha256": original.SCOPE, "catalog_sha256": original.CATALOG,
        "catalog_verifier_sha256": original.CATALOG_READBACK, "raw_sha256": original.RAW,
        "index_sha256": args.index_sha256}), "Compact report inputs differ")
    pilot = load_artifact_json(checked(args.pilot, PILOT_SHA))
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        with original.open_index(args.index, args.index_sha256) as index:
            result = verify_partition(reader, index, report, pilot)
    result.update(verification="passed", report_sha256=original.sha(report_bytes),
                  index_sha256=args.index_sha256, index_lineage=report["index_lineage"],
                  source_producer_sha256=report["producer_sha256"],
                  verifier_sha256=original.sha(Path(__file__).read_bytes()),
                  scientific_review_credit=0, production_credit=0)
    data = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.receipt, data)
    require(args.receipt.read_bytes() == data, "Saved compact readback differs")
    print(original.sha(data))


if __name__ == "__main__":
    main()
