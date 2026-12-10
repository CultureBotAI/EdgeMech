"""Trace the signed #619 compilation references to original article leads, 2026-12-10.

Inputs are the private signed roster, the #617 controls, frozen BacDive JSON and
Figshare table. The private gzip records each source attribution and release identity.
"""

import argparse
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from match_ijsem_shape_source_rows_20261209 import COMPILATION
from trace_compilation_gram_dois_20261210 import (
    DATASET_SHA,
    FIELDS,
    RAW_SHA,
    VERIFIED_PILOT,
    CompactCompilation,
    encoded,
    pinned,
    private_bytes,
    raw_identities,
    save_once,
    trace,
)

ROSTER = "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686"
PREVIOUS = "2516ff78c7d85ba141a1c26c671a680c9b3d1ee5554ccfadfc2bb22ef4858be5"
PILOT_SHA = "56813b732b8702f8456e44a530a7bf4c5df6053af1e76a21f07941f138a15c08"


def select_pairs(roster, pilot_ordinal=None):
    signed = roster["occurrences"]
    selected = {
        r["bacdive_id"]
        for r in signed
        if COMPILATION in r["direct_doi_keys"]
        and (pilot_ordinal is None or r["ordinal"] == pilot_ordinal)
    }
    originals = {key: {"positive": [], "negative": []} for key in selected}
    ids, enrolled = {}, set()
    for row in signed:
        strain, ordinal = row["bacdive_id"], row["ordinal"]
        if strain not in selected:
            continue
        originals[strain][row["sign"]].append({"ordinal": ordinal, "row_sha256": row["row_sha256"]})
        ids[ordinal] = row["occurrence_id"]
        if COMPILATION in row["direct_doi_keys"] and (
            pilot_ordinal is None or ordinal == pilot_ordinal
        ):
            enrolled.add(ordinal)
    pairs = {}
    for strain, signs in originals.items():
        (source,) = roster["records_by_bacdive_id"][str(strain)]
        pair = dict(source, bacdive_id=strain, originals=signs)
        pairs[source["raw_index"]] = pair
    return pairs, ids, enrolled


def assess_pairs(pairs, ids, enrolled, table, raw_path):
    identities, deposits, aliases = raw_identities(raw_path, pairs)
    rows = []
    for index, pair in pairs.items():
        for row in trace(pair, identities[index], table, deposits, aliases):
            ordinal = row["original"]["ordinal"]
            if ordinal not in enrolled:
                continue
            if (
                row["dataset_gram_comparison"] == "matches_comparator_sign"
                and not row["comparator_originals"]
            ):
                row["dataset_gram_comparison"] = "opposite_dataset_sign_without_released_comparator"
            rows.append(
                {
                    "occurrence_id": ids[ordinal],
                    "trace": row,
                    "comparator_occurrence_ids": [
                        ids[o["ordinal"]] for o in row["comparator_originals"]
                    ],
                }
            )
    ordered = sorted(rows, key=lambda item: item["trace"]["original"]["ordinal"])
    if [x["trace"]["original"]["ordinal"] for x in ordered] != sorted(enrolled):
        raise ValueError("The raw field-to-reference links do not reproduce the enrolled originals")
    return ordered


def report(phase, rows, previous):
    traces = [entry["trace"] for entry in rows]
    by_id = {r["original"]["ordinal"]: r for r in traces}
    if any(by_id.get(r["original"]["ordinal"]) != r for r in previous):
        raise ValueError("Changed or missing established compilation trace")
    doi_ordinals = defaultdict(list)
    dispositions = Counter()
    bibliography_roles = Counter()
    for row in traces:
        key = row["same_sign_article_lead"]
        comparison = row["dataset_gram_comparison"]
        if key:
            doi_ordinals[key].append(row["original"]["ordinal"])
            dispositions["same_sign_article_lead"] += 1
            roles = {m["role"] for m in row["independent_raw_roles_for_article"]}
            bibliography_roles["+".join(sorted(roles)) if roles else "absent_from_raw_record"] += 1
        elif comparison == "identity_unresolved":
            dispositions[row["identity_status"]] += 1
        elif comparison == "matches_compilation_owned_sign":
            dispositions["same_sign_without_usable_article_doi"] += 1
        else:
            dispositions[comparison] += 1
    return {
        "phase": phase,
        "inputs": {
            "signed_gram_inventory": ROSTER,
            "earlier_traces": PREVIOUS,
            "earlier_control": VERIFIED_PILOT,
            "raw": RAW_SHA,
            "dataset": DATASET_SHA,
        },
        "occurrences": rows,
        "same_sign_article_key_to_ordinals": dict(doi_ordinals),
        "summary": {
            "originals": len(rows),
            "subjects": len({r["bacdive_id"] for r in traces}),
            "preserved_earlier_traces": len(previous),
            "sign": dict(Counter(r["sign"] for r in traces)),
            "identity_status": dict(Counter(r["identity_status"] for r in traces)),
            "comparison": dict(Counter(r["dataset_gram_comparison"] for r in traces)),
            "disposition": dict(dispositions),
            "same_sign_article_keys": len(doi_ordinals),
            "independent_raw_roles_for_same_sign_leads": dict(bibliography_roles),
        },
        "individual_assessments_added": 0,
        "production_admissions_added": 0,
        "calibration_admissions_added": 0,
    }


def run(args):
    prior_pilot = pinned(args.prior_pilot, VERIFIED_PILOT)["records"]
    prior = pinned(args.prior_full, PREVIOUS)
    (control,) = prior_pilot
    if prior["verified_canary_sha256"] != VERIFIED_PILOT or control not in prior["records"]:
        raise ValueError("Unbound earlier control")
    previous_bytes = private_bytes(args.verified_canary) if args.verified_canary else None
    if previous_bytes is not None and hashlib.sha256(previous_bytes).hexdigest() != PILOT_SHA:
        raise ValueError("The complete authenticated one-original control is required")
    blob = private_bytes(args.roster)
    if hashlib.sha256(blob).hexdigest() != ROSTER:
        raise ValueError("Wrong signed Gram inventory")
    roster = json.loads(gzip.decompress(blob))
    full = previous_bytes is not None
    pilot_ordinal = control["original"]["ordinal"]
    pairs, ids, enrolled = select_pairs(roster, None if full else pilot_ordinal)
    if len(enrolled) != (3851 if full else 1):
        raise ValueError("Unexpected compilation-owned cohort size")
    with args.dataset.open("rb") as handle:
        table = CompactCompilation.read(handle, fields=FIELDS)
    rows = assess_pairs(pairs, ids, enrolled, table, args.raw)
    pilot_rows = [r for r in rows if r["trace"]["original"]["ordinal"] == pilot_ordinal]
    result = report("canary", pilot_rows, prior_pilot)
    if full:
        if gzip.decompress(previous_bytes) != encoded(result):
            raise ValueError("The full replay changed the prior one-original control")
        result = report("full", rows, prior["records"])
        result["verified_canary_sha256"] = PILOT_SHA
    payload = gzip.compress(encoded(result), compresslevel=6, mtime=0)
    save_once(args.output, payload, allow_existing_identical=False)
    if private_bytes(args.output) != payload:
        raise ValueError("Stored output changed")
    print(hashlib.sha256(payload).hexdigest(), json.dumps(result["summary"], sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("roster", "prior-pilot", "prior-full", "raw", "dataset", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-canary", type=Path)
    run(parser.parse_args())
