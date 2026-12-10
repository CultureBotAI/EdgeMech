"""Resolve #388 saved accession evidence by original ordinal, or list distinct keys, 2026-12-09.

Read only the accepted reports, source index and catalogue. One ordinal opens one
census shard; the complete key roster reads the accepted reports without a census scan.
"""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import measure_release_accession_coverage_20261209 as original
from aggregate_release_accession_results_20261209 import BINDINGS, INDEX, filenames
from bacdive_citation_json_20261208 import load_artifact_json
from lookup_release_bacdive_citations_20261209 import checked, open_lookup
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_release_accession_coverage_20261209 import require, same
from verify_release_accession_factored_20261209 import reopen_route, reopen_v3_route, resolve_source

ACCEPTED = "0de851c872b4ccc15e798bf43e80405cc55e5c764e35f2ea603b7fa6ab8f9337"
ROLES = (
    "record_doi",
    "reference_doi",
    "bibliography_doi",
    "text_candidate_also_typed",
    "record_externally_attributed_lead",
    "field_literal_doi",
    "field_pmid",
    "field_externally_attributed_lead",
)


def accepted_report(root, entry):
    i = entry["partition"]
    path, proof = filenames(root, i)
    receipt = load_artifact_json(checked(proof, entry["receipt_sha256"]))
    require(
        receipt["report_sha256"] == entry["report_sha256"]
        and receipt["verification"] == "passed"
        and receipt["partition"] == i,
        "Verifier does not bind this partition",
    )
    report = load_artifact_json(checked(path, entry["report_sha256"]))
    require(
        report["partition"] == i and report["bindings"] == BINDINGS, "Unexpected partition bindings"
    )
    return report


def identifiers(kind, data):
    keys = set()
    if kind == "record_doi_observations":
        for item in data:
            role = item["role"]
            if role == "text_candidate":
                if not item.get("also_in_typed_doi_field"):
                    continue
                role = "text_candidate_also_typed"
            require(role in ROLES[:4], "Unexpected catalogue DOI role")
            keys.add((role, item["normalized_doi"]))
    elif kind == "record_malformed_doi_leads":
        keys.update(
            ("record_externally_attributed_lead", r["attributed_doi"])
            for r in data
            if r.get("attributed_doi")
        )
    elif kind == "field_owner_references":
        for link in data:
            if link["resolution"] != "unique_reference":
                continue
            (target,) = link["reference_candidates"]
            keys.update(
                ("field_literal_doi", o["normalized_doi"]) for o in target["literal_reference_dois"]
            )
            if target["pmid"]:
                keys.add(("field_pmid", target["pmid"]))
            keys.update(
                ("field_externally_attributed_lead", r["attributed_doi"])
                for r in target["externally_attributed_malformed_leads"]
                if r.get("attributed_doi")
            )
    else:
        raise ValueError("Unknown saved evidence source")
    return sorted(keys)


def key_reader(reader, index):
    @lru_cache(maxsize=240000)
    def source_keys(source_json, kind, field_ptr):
        source = load_artifact_json(source_json)
        record = {k: source[k] for k in ("record_index", "record_pointer", "bacdive_id")}
        return identifiers(kind, resolve_source(source, kind, record, reader, index, field_ptr))

    def selected_keys(reopened):
        if reopened["resolution"] != "unique_exact_accession":
            return set()
        (record,) = reopened["candidate_records"]
        require(
            reopened["selected_record_pointer"] == record["record_pointer"], "Wrong selected record"
        )
        found = set()
        for kind in ("record_doi_observations", "record_malformed_doi_leads"):
            found.update(source_keys(encoded(record[kind + "_source"]), kind, None))
        for field in record["matched_collection_fields"]:
            found.update(
                source_keys(
                    encoded(field["field_owner_references_source"]),
                    "field_owner_references",
                    field["collection_field_pointer"],
                )
            )
        return found

    return selected_keys


def one(reader, index, root, roster, ordinal, expected, *, read_report=accepted_report):
    direct = reader.lookup(ordinal, expected)
    part = bisect_left(reader.ends, ordinal)
    table, _ = reader.shard(part)
    start = reader.census["partitions"][part]["first_row"]
    raw = table.slice(ordinal - start, 1).column("source_row")[0].as_py()
    tokens, unsupported = original.endpoints(raw, reader.census["source"]["header"])
    result = {
        "ordinal": ordinal,
        "occurrence_id": direct["occurrence_id"],
        "row_sha256": direct["row_sha256"],
        "explicit_release_lookup": direct,
        "accession_routes": [],
        "unsupported_strain_endpoint_roles": unsupported,
        "accepted_unique_accession_keys": {},
    }
    if direct["scope_disposition"] != "eligible" or not tokens:
        result["accession_state"] = (
            "excluded" if direct["scope_disposition"] != "eligible" else "no_supported_accession"
        )
        return result
    entry = roster[part]
    report = read_report(root, entry)
    rows = report["bibliographic_provenance"]
    offset = bisect_left(rows, ordinal, key=lambda r: r["ordinal"])
    require(
        offset < len(rows) and rows[offset]["ordinal"] == ordinal,
        "Supported occurrence not in accepted report",
    )
    row = rows[offset]
    require(
        same(
            [
                row["occurrence_id"],
                row["row_sha256"],
                row["explicit_locators"],
                row["unresolved_release_inputs"],
                row["unsupported_strain_endpoint_roles"],
            ],
            [
                direct["occurrence_id"],
                direct["row_sha256"],
                direct["release_locators"],
                direct["unresolved_release_inputs"],
                unsupported,
            ],
        ),
        "Release or source locator differs",
    )
    result.update(
        accession_state="saved_occurrence",
        partition=part,
        report_sha256=entry["report_sha256"],
        receipt_sha256=entry["receipt_sha256"],
    )
    accepted = defaultdict(set)
    for (token, roles), route in zip(sorted(tokens.items()), row["accession_routes"], strict=True):
        require(
            (route["collection_token"], route["endpoint_roles"]) == (token, roles),
            "Different accession role",
        )
        expanded = reopen_route(route["route_ref"], report["payloads"], set(), reader, index)
        result["accession_routes"].append(
            {"collection_token": token, "endpoint_roles": roles, "route": expanded}
        )
        if expanded["resolution"] == "unique_exact_accession":
            (record,) = expanded["candidate_records"]
            for kind in ("record_doi_observations", "record_malformed_doi_leads"):
                for role, key in identifiers(kind, record[kind]):
                    accepted[role].add(key)
            for field in record["matched_collection_fields"]:
                for role, key in identifiers(
                    "field_owner_references", field["field_owner_references"]
                ):
                    accepted[role].add(key)
    result["accepted_unique_accession_keys"] = {role: sorted(accepted[role]) for role in ROLES}
    return result


def key_roster(reader, index, root, roster, ordinal):
    totals = Counter()
    keys = defaultdict(set)
    selected_keys = key_reader(reader, index)
    if ordinal is not None:
        require(1 <= ordinal <= reader.ends[-1], "Ordinal outside release")
        selection = [bisect_left(reader.ends, ordinal)]
    else:
        selection = sorted(roster)
    for i in selection:
        if i not in roster:
            continue
        report = accepted_report(root, roster[i])
        seen = {}
        for row in report["bibliographic_provenance"]:
            if ordinal is not None and row["ordinal"] != ordinal:
                continue
            totals["supported_occurrences"] += 1
            found = set()
            unique = False
            for route in row["accession_routes"]:
                reference = route["route_ref"]
                if reference not in seen:
                    reopened = reopen_v3_route(reference, report["payloads"], set())
                    seen[reference] = (
                        reopened["resolution"] == "unique_exact_accession",
                        selected_keys(reopened),
                    )
                is_unique, candidates = seen[reference]
                unique |= is_unique
                found.update(candidates)
            totals["uniquely_matched_occurrences"] += unique
            for role in {r for r, _ in found}:
                totals["occurrences_" + role] += 1
            for role, key in found:
                keys[role].add(key)
    if ordinal is None:
        require(
            len(selection) == 254
            and totals["supported_occurrences"] == 326071
            and totals["uniquely_matched_occurrences"] == 319740,
            "Saved population differs",
        )
    typed = keys["reference_doi"] | keys["bibliography_doi"]
    return {
        "only_ordinal": ordinal,
        "counts": dict(totals),
        "distinct_keys": {role: len(keys[role]) for role in ROLES},
        "distinct_record_bibliographic_dois": len(typed),
        "identifiers_by_role": {role: sorted(keys[role]) for role in ROLES},
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("lookup", "keys"))
    cli.add_argument("--ordinal", type=int)
    cli.add_argument("--occurrence-id")
    for name in (
        "accepted",
        "reports",
        "census",
        "scope",
        "catalog",
        "catalog-verifier",
        "index",
        "output",
    ):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    if (args.mode == "lookup" and args.ordinal is None) or (
        args.mode == "keys" and args.occurrence_id
    ):
        cli.error("Lookup requires --ordinal; --occurrence-id applies to lookup only")
    product = load_artifact_json(checked(args.accepted, ACCEPTED))
    roster = {r["partition"]: r for r in product["partitions"]}
    with (
        open_lookup(args.census, args.scope, args.catalog, args.catalog_verifier) as reader,
        original.open_index(args.index, INDEX) as index,
    ):
        observed = (
            one(reader, index, args.reports, roster, args.ordinal, args.occurrence_id)
            if args.mode == "lookup"
            else key_roster(reader, index, args.reports, roster, args.ordinal)
        )
    data = encoded(
        {
            "mode": args.mode,
            "accepted_aggregate_sha256": ACCEPTED,
            "bindings": BINDINGS,
            "result": observed,
            "scientific_review_credit": 0,
            "production_credit": 0,
        }
    )
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Saved lookup differs")
    print(digest(data))


if __name__ == "__main__":
    main()
