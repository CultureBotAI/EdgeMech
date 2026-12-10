"""Find signed Gram originals with field-linked M5 paper bodies, December 10, 2026.

Inputs: #619 fields, #621 compilation traces, two-host verified objects, review history
and original BacDive. Writes private preparation candidates. No scientific credit.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from cached_bacdive_shape_queue_20261210 import (
    COMPILER,
    bodies,
    digest,
    encoded,
    private_read,
    save_once,
)
from screen_cached_shape_history_20261210 import screen_ids
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

PINS = {
    "fields": "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686",
    "traces": "3cc81fef55939a67feab5df73f32f1446dfc543481fa1813fab42595e1ff5c74",
    "availability": "9f1cab2b7c72a980a132f8ab980ad562ebafaaf053a8e97390f4e0a028ebc00e",
    "ledger": "c6c7f7a7496fb9b8a3c71556c73c9158f8e01fef6a6baa07575783398d934879",
}
CANARY_SHA = "2ace335218c11f124081aff938721fa64b09e80a2ab67fc6a14428cebc192bb2"


def checked(path, key):
    raw = private_read(path)
    if digest(raw) != PINS[key]:
        raise ValueError(f"Incorrect {key} source")
    return json.loads(gzip.decompress(raw) if key in {"fields", "traces"} else raw)


def field_owners(observations):
    owners = defaultdict(list)
    for field in observations:
        for binding in field["bindings"]:
            if binding["resolution"] != "unique":
                continue
            item, = binding["items"]
            for mention in item["doi_mentions"]:
                owners[mention["normalized_doi"]].append({
                    "field": field["field_pointer"], "reference_field": field["reference_field"],
                    "reference_id": binding["raw_id"], "item": item["pointer"], "doi_mention": mention,
                })
    return owners


def paper_routes(row, observations, traces, available):
    routes = defaultdict(list)
    owners = field_owners(observations)
    if sorted(owners) != row["direct_doi_keys"]:
        raise ValueError("Direct DOI roster differs from the resolved observation references")
    for doi, witnesses in owners.items():
        typed = [w for w in witnesses if w["doi_mention"]["role"] in {"reference_doi", "bibliography_doi"}]
        if typed and doi in available and doi != COMPILER:
            routes[doi].append({"kind": "direct_field", "owners": typed})
    entry = traces.get(row["ordinal"])
    if entry:
        trace = entry["trace"]
        if (entry["occurrence_id"] != row["occurrence_id"] or trace["sign"] != row["sign"]
                or trace["original"]["row_sha256"] != row["row_sha256"] or COMPILER not in row["direct_doi_keys"]):
            raise ValueError("Compilation lookup diverges from the signed original")
        doi = trace["same_sign_article_lead"]
        if doi and doi != COMPILER and doi in available:
            if trace["dataset_gram_comparison"] != "matches_compilation_owned_sign" or not trace["identity_witness"]:
                raise ValueError("Original article lead lacks the strain or sign match")
            routes[doi].append({"kind": "strain_and_sign_matched_compilation",
                                "identity_status": trace["identity_status"],
                                "field_to_compilation": trace["compilation_links"],
                                "identity_witness": trace["identity_witness"]})
    return {doi: {"routes": origins, "verified_m5_objects": available[doi]} for doi, origins in routes.items()}


def candidates(args, only):
    fields = checked(args.fields, "fields")
    traces = {e["trace"]["original"]["ordinal"]: e for e in checked(args.traces, "traces")["occurrences"]}
    available = bodies(checked(args.availability, "availability")["resources"])
    history = screen_ids(args.history)
    ledger = checked(args.ledger, "ledger")
    authored = history.pop("authored_112") | {r["occurrence_id"] for r in ledger["rows"]}
    if len(authored) != ledger["summary"]["distinct_current_authored"]:
        raise ValueError("Incomplete cumulative authored population")
    history["authored_at_cutoff"] = authored
    queued = []
    by_index = defaultdict(list)
    for row in fields["occurrences"]:
        if only is not None and row["ordinal"] != only:
            continue
        records = fields["records_by_bacdive_id"][str(row["bacdive_id"])]
        if len(records) != 1:
            if row["direct_doi_keys"] or row["ordinal"] in traces:
                raise ValueError("Citation lead without a unique raw record")
            continue
        record, = records
        papers = paper_routes(row, record["observations"][row["sign"]], traces, available)
        if papers:
            index = record["raw_index"]
            member = {"original": row, "raw_index": index, "papers": papers,
                      "prior_matches": sorted(label for label, ids in history.items() if row["occurrence_id"] in ids)}
            by_index[index].append(member)
            queued.append(member)
    for index, record in iter_records(args.raw):
        for member in by_index.pop(index, []):
            if record["General"]["BacDive-ID"] != member["original"]["bacdive_id"]:
                raise ValueError("Raw strain identity differs from the signed original")
            member["names"] = [{"pointer": ptr, "species": item.get("species"),
                                "designation": item.get("strain designation")}
                               for ptr, item in nested_entries(record, "Name and taxonomic classification", f"/{index}")]
    if by_index:
        raise ValueError("Missing original raw record")
    return queued, {key: len(ids) for key, ids in history.items()}


def report(rows, history, phase):
    return {"phase": phase, "input_sha256": {**PINS, "raw": RAW_SHA}, "history_cutoff": history,
            "cases": rows, "with_verified_paper": len(rows),
            "outside_checked_history_and_frozen": sum(not r["prior_matches"] for r in rows),
            "body_routes": dict(Counter(route["kind"] for r in rows for p in r["papers"].values()
                                        for route in p["routes"])),
            "live_reservations_checked": False, "new_individual_assessments": 0,
            "new_calibration_admissions": 0, "new_production_admissions": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in (*PINS, "history", "raw", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--pilot-ordinal", required=True, type=int)
    parser.add_argument("--verified-canary", type=Path)
    args = parser.parse_args()
    prior = None
    if args.verified_canary:
        prior = private_read(args.verified_canary)
        if digest(prior) != CANARY_SHA:
            raise ValueError("Supply the verified signed-original canary")
    rows, history = candidates(args, None if args.verified_canary else args.pilot_ordinal)
    one = [r for r in rows if r["original"]["ordinal"] == args.pilot_ordinal]
    if len(one) != 1:
        raise ValueError("Canary must have an exact signed original and a verified paper")
    result = report(one, history, "canary")
    if prior is not None:
        if prior != encoded(result):
            raise ValueError("Previously saved canary no longer matches")
        result = report(rows, history, "full")
        result["canary_sha256"] = digest(prior)
    payload = encoded(result)
    save_once(args.out, payload)
    if private_read(args.out) != payload:
        raise ValueError("Private queue readback mismatch")
    print(digest(payload), len(rows), result["outside_checked_history_and_frozen"])


if __name__ == "__main__":
    main()
