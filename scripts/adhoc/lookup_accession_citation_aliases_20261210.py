"""Recover the six #533 external reference aliases on verified #393 accession routes.

#544, 2026-12-10. Supply the two accepted reports and the original census,
scope, catalogue, accession database and partitions. Write one private report.
"""

import argparse
import os
import stat
import tempfile
from bisect import bisect_left
from collections import Counter
from functools import lru_cache
from pathlib import Path

import lookup_saved_accession_citations_20261209 as saved

ALIASES = "5df5428e46e67bb5f770bb0c19a93893546347c086cef346d34d8a863ae4ef29"


def matched_sources(native, by_record):
    """Preserve the individual raw reference, collection field and explicit overlap."""
    direct = native["explicit_release_lookup"]
    explicit_pointers = {
        mention["pointer"]
        for strain in direct["strains"]
        if strain["resolution"] == "unique_raw_record"
        for record in strain["records"]
        for mention in record["doi_occurrences"]
    }
    matches = {}
    for item in native["accession_routes"]:
        route = item["route"]
        ptr = route["selected_record_pointer"]
        if route["resolution"] != "unique_exact_accession" or ptr not in by_record:
            continue
        (record,) = route["candidate_records"]
        alias = by_record[ptr]
        mention = alias["raw_mention"]
        if not (
            ptr == record["record_pointer"]
            and alias["raw_bacdive_id"] == record["bacdive_id"]
            and mention in record["record_doi_observations"]
            and alias["same_record_indexed_key_mentions"]
            == [
                obs
                for obs in record["record_doi_observations"]
                if obs["normalized_doi"] == alias["external_acquisition"]["doi"]
            ]
        ):
            raise ValueError("Accession raw owner differs from reviewed source")
        key = mention["pointer"]
        match = matches.setdefault(
            key,
            {
                "raw_reference_pointer": key,
                "same_reference_already_reached_by_explicit_locator": key in explicit_pointers,
                "collection_routes": [],
            },
        )
        fields = record["matched_collection_fields"]
        field_matches = [
            link["reference_id_pointer"]
            for field in fields
            for link in field["field_owner_references"]
            if link["resolution"] == "unique_reference"
            and link["reference_id"] == mention["reference_id"]
            and any(
                target["reference_pointer"] == mention["reference_pointer"]
                and mention in target["literal_reference_dois"]
                for target in link["reference_candidates"]
            )
        ]
        match["collection_routes"].append(
            {
                "collection_token": item["collection_token"],
                "endpoint_roles": item["endpoint_roles"],
                "matched_collection_fields": fields,
                "field_references_with_this_raw_doi": field_matches,
            }
        )
    return list(matches.values())


def census(args, reader, index, roster, by_record):
    # Keep at most one authenticated report in memory, shared with the ordinary one-row reader.
    @lru_cache(maxsize=1)
    def partition(i):
        return saved.accepted_report(args.reports, roster[i])

    def get_report(root, entry):
        return partition(entry["partition"])

    def read(ordinal, occurrence_id):
        native = saved.one(
            reader, index, args.reports, roster, ordinal, occurrence_id, read_report=get_report
        )
        direct = native["explicit_release_lookup"]
        return {
            "ordinal": ordinal,
            "occurrence_id": native["occurrence_id"],
            "row_sha256": native["row_sha256"],
            "scope_disposition": direct["scope_disposition"],
            "explicit_release_locators": direct["release_locators"],
            "accession_state": native["accession_state"],
            "matches": matched_sources(native, by_record),
        }

    if args.ordinal is not None:
        return [read(args.ordinal, args.occurrence_id)]
    rows = []
    for i in sorted(roster):
        report = partition(i)
        selected = {
            ref
            for ref, node in report["payloads"].items()
            if node["node_kind"] == "accession_route"
            and node["value"]["resolution"] == "unique_exact_accession"
            and node["value"]["selected_record_pointer"] in by_record
        }
        for row in report["bibliographic_provenance"]:
            if any(route["route_ref"] in selected for route in row["accession_routes"]):
                current = read(row["ordinal"], row["occurrence_id"])
                if not current["matches"] or bisect_left(reader.ends, row["ordinal"]) != i:
                    raise ValueError("Original release row does not resolve the saved match")
                rows.append(current)
    return rows


def summarize(rows):
    ids = [row["occurrence_id"] for row in rows]
    ordinals = [row["ordinal"] for row in rows]
    if len(set(ids)) != len(ids) or ordinals != sorted(set(ordinals)):
        raise ValueError("Duplicate or disordered original occurrences")
    counts = Counter()
    for row in rows:
        matches = row["matches"]
        if not matches:
            continue
        counts["distinct_matching_occurrences"] += 1
        counts[
            "with_any_explicit_locator"
            if row["explicit_release_locators"]
            else "without_explicit_locator"
        ] += 1
        counts["occurrences_with_same_reference_by_explicit_locator"] += any(
            m["same_reference_already_reached_by_explicit_locator"] for m in matches
        )
        counts["occurrences_with_an_additional_accession_reference"] += any(
            not m["same_reference_already_reached_by_explicit_locator"] for m in matches
        )
        counts["occurrence_reference_pairs"] += len(matches)
        counts["occurrences_with_alias_raw_doi_on_matched_collection_field"] += any(
            route["field_references_with_this_raw_doi"]
            for m in matches
            for route in m["collection_routes"]
        )
    return dict(counts)


def publish(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent) as stage:
        stage.write(data)
        stage.flush()
        os.fsync(stage.fileno())
        os.link(stage.name, path)
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
            held = os.fstat(stream.fileno())
            if not (
                os.path.samestat(held, os.fstat(stage.fileno()))
                and stat.S_ISREG(held.st_mode)
                and stat.S_IMODE(held.st_mode) == 0o600
                and stream.read() == data
                and os.path.samestat(held, path.lstat())
            ):
                raise ValueError("Private output differs")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in (
        "aliases",
        "accepted",
        "reports",
        "census",
        "scope",
        "catalog",
        "catalog-verifier",
        "index",
        "out",
    ):
        cli.add_argument("--" + name, type=Path, required=True)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--ordinal", type=int)
    group.add_argument("--all", action="store_true")
    cli.add_argument("--occurrence-id")
    args = cli.parse_args()
    if args.occurrence_id and args.ordinal is None:
        cli.error("--occurrence-id requires --ordinal")
    aliases = saved.load_artifact_json(saved.checked(args.aliases, ALIASES))
    by_record = {
        "/" + match["raw_mention"]["pointer"].split("/")[1]: match
        for occ in aliases["occurrences"]
        for match in occ["acquisition_matches"]
    }
    accepted = saved.load_artifact_json(saved.checked(args.accepted, saved.ACCEPTED))
    roster = {entry["partition"]: entry for entry in accepted["partitions"]}
    with (
        saved.open_lookup(args.census, args.scope, args.catalog, args.catalog_verifier) as reader,
        saved.original.open_index(args.index, saved.INDEX) as index,
    ):
        rows = census(args, reader, index, roster, by_record)
    data = saved.encoded(
        {
            "schema": "accession-citation-aliases-v1",
            "accepted_reports_sha256": saved.ACCEPTED,
            "aliases_sha256": ALIASES,
            "bindings": saved.BINDINGS,
            "ordinal_filter": args.ordinal,
            "alias_sources": {v["raw_mention"]["pointer"]: v for v in by_record.values()},
            "rows": rows,
            "counts": summarize(rows),
            "new_original_leads": 0,
            "scientific_credit": 0,
            "calibration_credit": 0,
            "production_credit": 0,
        }
    )
    publish(args.out, data)
    print(saved.digest(data))


if __name__ == "__main__":
    main()
