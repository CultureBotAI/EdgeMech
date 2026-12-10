"""Compare the frozen deposit cohort with verified older accession routes, 2026-12-10.

Inputs are the two pinned private deposit products and the #391 partition roster.
The output groups physical occurrences, preserving prior flags and current DOI keys.
"""

import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from audit_bacdive_deposit_references_20261210 import ID, PILOT, STRAIN, accession_slug, encoded
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from verify_bacdive_citation_sidecars_20261208 import require

ROSTER = "afd691f9e4741ba0f58fe4b9ef9a0afb49b65f2cbf5e47f633e97027f66860a8"
ONE = "a0e95e55069cabaf767f247cbd237e23d190757ffb65a4b33bd2601686b5faaa"
FULL = "075992bce97618b50061ec4947fc35e8c449c32ca4bb16eaa9d930fa6e6e70e8"
PILOT_RESULT = "9973aa6a71bfe80aeb34627d506968c9950aa5f9b6689c96ef45e17b31c180ec"

PART_SIZE = 20_000


def compare_row(row, old, nodes, measured):
    outcome = {k: row[k] for k in ID}
    outcome.update(
        prior="partition_outside_accession_roster" if not measured else "no_supported_route_row",
        prior_record_bibliography=None,
        prior_field_publication=None,
        shared_field_current_dois=[],
        current_own_doi=bool(row["own_reference_dois"]),
    )
    if old is None:
        return outcome
    require(all(old[k] == row[k] for k in ID), "Prior physical identity differs")
    routes = [
        r
        for r in old["accession_routes"]
        if "object" in r["endpoint_roles"]
        and STRAIN + accession_slug(r["collection_token"]) == row["target"]
    ]
    if not routes:
        outcome["prior"] = "no_matching_object_route"
        return outcome
    require(len(routes) == 1, "Multiple earlier target routes")
    r = routes[0]
    route = nodes[r["route_ref"]]
    require(route["node_kind"] == "accession_route", "Wrong prior route payload")
    data = route["value"]
    outcome["prior"] = data["resolution"]
    if data["resolution"] != "unique_exact_accession":
        return outcome
    (candidate_ref,) = data["candidate_record_refs"]
    candidate = nodes[candidate_ref]
    require(candidate["node_kind"] == "candidate_record", "Wrong prior record payload")
    record = candidate["value"]
    require(
        data["selected_record_pointer"] == record["record_pointer"] == f"/{record['record_index']}",
        "Prior selected record differs",
    )
    if (
        record["bacdive_id"] != row["bacdive_id"]
        or record["record_index"] not in row["record_indices"]
    ):
        outcome["prior"] = "unique_different_subject_record"
        return outcome
    require(
        any(
            loc["release_field"] == "subject" and loc["bacdive_id"] == row["bacdive_id"]
            for loc in old["explicit_locators"]
        ),
        "Source locator differs",
    )
    outcome["prior_record_bibliography"] = r["bibliographic_flags"]["record_context_bibliography"]
    earlier = {f["collection_field_pointer"] for f in record["matched_collection_fields"]}
    current = {
        p
        for idx, p, token in row["collection_matches"]
        if idx == record["record_index"] and token == r["collection_token"]
    }
    if not current or earlier != current:
        outcome["prior"] = "same_subject_different_field_set"
        return outcome
    outcome["prior"] = "same_subject_token_and_field"
    outcome["prior_field_publication"] = r["bibliographic_flags"]["field_linked_publication"]
    if outcome["prior_field_publication"] and len(earlier) == 1:
        outcome["shared_field_current_dois"] = row["own_reference_dois"]
    return outcome


def compare(current, roster, directory):
    by_part = defaultdict(dict)
    for row in current:
        n = row["ordinal"]
        section = by_part[(n - 1) // PART_SIZE]
        require(n > 0 and n not in section, "Duplicate or invalid current ordinal")
        section[n] = row
    results, used = [], []
    for part, wanted in sorted(by_part.items()):
        if part not in roster:
            results.extend(compare_row(r, None, {}, False) for r in wanted.values())
            continue
        report_sha, receipt_sha = roster[part]
        receipt = json.loads(checked(directory / f"partition-{part}-readback.json", receipt_sha))
        require(
            receipt["verification"] == "passed"
            and receipt["partition"] == part
            and receipt["report_sha256"] == report_sha,
            "Incorrect prior receipt",
        )
        report = json.loads(checked(directory / f"partition-{part}.json", report_sha))
        require(
            report["partition"] == part
            and report["first_row"] == part * PART_SIZE + 1
            and report["last_row"] >= max(wanted),
            "Incorrect prior partition bounds",
        )
        prior = {}
        for old in report["bibliographic_provenance"]:
            n = old["ordinal"]
            if n in wanted:
                require(n not in prior, "Duplicate prior ordinal")
                prior[n] = old
        for n, row in wanted.items():
            results.append(compare_row(row, prior.get(n), report["payloads"], True))
        used.append(part)
    return sorted(results, key=lambda r: r["ordinal"]), used


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "current", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    expected = ONE if args.one else FULL
    source = checked(args.current, expected)
    roster_bytes = checked(args.root / "accession-partition-actuals/all-roster.tsv", ROSTER)
    roster = {
        int(p): (r, s) for p, r, s in (line.split() for line in roster_bytes.decode().splitlines())
    }
    with gzip.open(io.BytesIO(source), "rb") as stream:
        rows, used = compare(
            ijson.items(stream, "rows.item"),
            roster,
            args.root / "accession-factored-m1/partition150-guarded",
        )
    (pilot,) = (r for r in rows if r["ordinal"] == PILOT)
    require(len(rows) == (1 if args.one else 151_995), "Current cohort size differs")
    if not args.one:
        prior = json.loads(gzip.decompress(checked(args.verified_pilot, PILOT_RESULT)))
        require(prior["rows"] == [pilot], "Current full differs from the verified pilot")
    result = {
        "current_sha256": expected,
        "roster_sha256": ROSTER,
        "partitions_checked": used,
        "prior_dispositions": dict(Counter(r["prior"] for r in rows)),
        "rows": rows,
        "prior_record_bibliography_originals": sum(
            r["prior_record_bibliography"] is True for r in rows
        ),
        "prior_field_publication_originals": sum(
            r["prior_field_publication"] is True for r in rows
        ),
        "same_field_prior_publication_and_current_typed_doi_originals": sum(
            bool(r["shared_field_current_dois"]) for r in rows
        ),
        "distinct_current_keys_in_that_intersection": len(
            {k for r in rows for k in r["shared_field_current_dois"]}
        ),
        "new_individual_assessments": 0,
    }
    output = encoded(result)
    publish(args.out, output)
    print(digest(output))


if __name__ == "__main__":
    main()
