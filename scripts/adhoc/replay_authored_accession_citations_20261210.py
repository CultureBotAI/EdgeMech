"""Compare saved collection accessions with the explicit DOI lookup for 167 originals.

2026-12-10, EdgeMech #391/#546. Read the accepted private inputs and write
one private gzip result. Only unique routes contribute keys to the totals.
"""

import argparse
import gzip
import os
import stat
from collections import Counter
from functools import lru_cache
from pathlib import Path

import lookup_accession_citation_aliases_20261210 as aliases
import lookup_saved_accession_citations_20261209 as saved

AUTHORED = "3c7c3e95f685f3c17cbbdd5b621541acde324ac23c4a0968abbcd9f0961577cd"
ALIAS_REPORT = "f2f641406dfe915ec739fd70aa4a9d4389210b606078d225261f3975f5ae0d31"
PILOT = "f26009c0a7f8f3ffc6e7beae791a3520f353429199a10ad12ba2175c6fd5aae3"
TYPED = {"reference_doi", "bibliography_doi"}


def mentions(strains):
    return [
        (item["pointer"], tuple(item["character_span"]), item["role"], item["normalized_doi"])
        for strain in strains
        for record in strain["records"]
        for item in record["doi_occurrences"]
    ]


def compare(entry, direct, native, by_record, prior_matches):
    if (
        native["row_sha256"] != entry["row_sha256"]
        or native["occurrence_id"] != entry["occurrence_id"]
        or native["ordinal"] != entry["ordinal"]
        or native["explicit_release_lookup"]["scope_disposition"] != "eligible"
        or any(
            direct[key] != native["explicit_release_lookup"][key]
            for key in (
                "ordinal",
                "row_sha256",
                "occurrence_id",
                "record_resolution",
                "scope_disposition",
                "release_locators",
            )
        )
        or direct["record_resolution"] != entry["record_resolution"]
        or sorted(mentions(direct["strains"]))
        != sorted(mentions(native["explicit_release_lookup"]["strains"]))
    ):
        raise ValueError("Explicit and accession reports describe different original sources")
    matches = aliases.matched_sources(native, by_record)
    if matches != prior_matches:
        raise ValueError("Reviewed accession aliases differ")
    direct_keys = {key for _, _, role, key in mentions(direct["strains"]) if role in TYPED}
    accepted = native["accepted_unique_accession_keys"]
    accession_keys = {key for role in TYPED for key in accepted.get(role, [])}
    return {
        "ordinal": entry["ordinal"],
        "occurrence_id": entry["occurrence_id"],
        "row_sha256": entry["row_sha256"],
        "direct_report_sha256": entry["report_sha256"],
        "explicit_resolution": direct["record_resolution"],
        "explicit_typed_keys": sorted(direct_keys),
        "accession_typed_keys": sorted(accession_keys),
        "additional_typed_keys_for_original": sorted(accession_keys - direct_keys),
        "reviewed_alias_matches": matches,
        **{
            key: value
            for key, value in native.items()
            if key not in {"explicit_release_lookup", "ordinal", "occurrence_id", "row_sha256"}
        },
    }


def summarize(rows):
    direct = {key for row in rows for key in row["explicit_typed_keys"]}
    accession = {key for row in rows for key in row["accession_typed_keys"]}
    routes = [r["route"]["resolution"] for row in rows for r in row["accession_routes"]]
    return {
        "originals": len(rows),
        "accession_states": dict(Counter(row["accession_state"] for row in rows)),
        "route_resolutions": dict(Counter(routes)),
        "originals_with_unique_route": sum(
            any(
                r["route"]["resolution"] == "unique_exact_accession"
                for r in row["accession_routes"]
            )
            for row in rows
        ),
        "originals_with_accession_typed_doi": sum(
            bool(row["accession_typed_keys"]) for row in rows
        ),
        "originals_gaining_typed_key": sum(
            bool(row["additional_typed_keys_for_original"]) for row in rows
        ),
        "distinct_direct_typed_keys": len(direct),
        "distinct_accession_typed_keys": len(accession),
        "distinct_keys_in_union": len(direct | accession),
        "accession_keys_absent_from_direct_population": sorted(accession - direct),
        "accepted_distinct_keys_by_role": {
            role: len(
                {key for row in rows for key in row["accepted_unique_accession_keys"].get(role, [])}
            )
            for role in saved.ROLES
        },
        "originals_with_reviewed_alias": sum(bool(row["reviewed_alias_matches"]) for row in rows),
    }


def product(args):
    base = args.evidence
    direct_dir = base / "authored-bacdive-citation-replay-20261210"
    authored = saved.load_artifact_json(saved.checked(direct_dir / "index-full.json", AUTHORED))
    accepted = saved.load_artifact_json(
        saved.checked(base / "accession-partition-actuals/all.json", saved.ACCEPTED)
    )
    registry = saved.load_artifact_json(
        saved.checked(base / "accession-alias-scope-20261210/full.json", ALIAS_REPORT)
    )
    by_record = {
        "/" + key.split("/")[1]: source for key, source in registry["alias_sources"].items()
    }
    alias_rows = {r["occurrence_id"]: r["matches"] for r in registry["rows"]}
    roster = {r["partition"]: r for r in accepted["partitions"]}
    reports = base / "accession-factored-m1/partition150-guarded"

    @lru_cache(maxsize=1)
    def partition(i):
        return saved.accepted_report(reports, roster[i])

    def read_partition(root, entry):
        return partition(entry["partition"])

    rows = []
    with (
        saved.open_lookup(
            args.census,
            base / "selected-review-scope-v1",
            base / "doi-full.sqlite",
            base / "doi-full-readback-v2.json",
        ) as reader,
        saved.original.open_index(
            base / "accession-factored-m1/index/accessions.sqlite", saved.INDEX
        ) as index,
    ):
        for entry in authored["rows"]:
            if args.ordinal is not None and entry["ordinal"] != args.ordinal:
                continue
            direct = saved.load_artifact_json(
                saved.checked(direct_dir / entry["file"], entry["report_sha256"])
            )
            native = saved.one(
                reader,
                index,
                reports,
                roster,
                entry["ordinal"],
                entry["occurrence_id"],
                read_report=read_partition,
            )
            rows.append(
                compare(
                    entry, direct, native, by_record, alias_rows.get(entry["occurrence_id"], [])
                )
            )
    if not rows:
        raise ValueError("Selected original absent")
    return {
        "authored_index_sha256": AUTHORED,
        "accepted_accession_sha256": saved.ACCEPTED,
        "reviewed_alias_sha256": ALIAS_REPORT,
        "bindings": saved.BINDINGS,
        "rows": rows,
        "selected_ordinal": args.ordinal,
        "summary": summarize(rows),
        "by_explicit_resolution": {
            state: summarize([r for r in rows if r["explicit_resolution"] == state])
            for state in sorted({r["explicit_resolution"] for r in rows})
        },
        "scientific_credit": 0,
        "production_credit": 0,
    }


def private_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or stat.S_IMODE(before.st_mode) != 0o600:
            raise ValueError("Expected a private regular file")
        data = stream.read()
        after = path.lstat()
        if not os.path.samestat(before, after) or before.st_mode != after.st_mode:
            raise ValueError("Private readback changed")
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("evidence", "census", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ordinal", type=int)
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = None
    if args.verified_pilot:
        pilot_bytes = private_read(args.verified_pilot)
        if saved.digest(pilot_bytes) != PILOT:
            raise ValueError("Unrecognized pilot receipt")
        pilot = saved.load_artifact_json(gzip.decompress(pilot_bytes))
    result = product(args)
    if pilot is not None:
        pilot_rows = [r for r in result["rows"] if r["ordinal"] == pilot["selected_ordinal"]]
        if len(pilot_rows) != 1 or not any(
            route["route"]["resolution"] == "unique_exact_accession"
            for route in pilot_rows[0]["accession_routes"]
        ):
            raise ValueError("Expected one enrolled uniquely resolved pilot")
        expected = dict(
            result,
            selected_ordinal=pilot["selected_ordinal"],
            rows=pilot_rows,
            summary=summarize(pilot_rows),
            by_explicit_resolution={pilot_rows[0]["explicit_resolution"]: summarize(pilot_rows)},
        )
        if pilot != expected:
            raise ValueError("Full output differs from verified pilot")
    data = gzip.compress(saved.encoded(result), compresslevel=9, mtime=0)
    saved.save_once(args.out, data)
    if private_read(args.out) != data:
        raise ValueError("Private output differs")
    print(saved.digest(data), len(result["rows"]))


if __name__ == "__main__":
    main()
