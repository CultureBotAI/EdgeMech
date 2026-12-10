"""Compare M1 and M5 paper access at each verified field-citation binding (2026-12-10).

Combines the #752 frozen authored-case worklist and a digest-verified two-host
holdings comparison. Outputs private case/DOI receipts and coverage counts.
Scientific assessment and evidence depth are independent of these holdings.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import BODY, encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

WORKLIST = "697095b2c5d6bbc35c267c6fd04de11a7cfddf773ad63e2f6b1e5b618b577bb1"
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"
MENTIONS = "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa"
PILOT = 3451217
HOSTS = ("m1", "m5")
SHA256 = re.compile(r"[a-f0-9]{64}")


def validate_holdings(holdings):
    require(holdings["only_doi"] is None, "Expected a complete two-host measurement")
    require(holdings["source_roster_sha256"] == ROSTER and holdings["source_mentions_sha256"] == MENTIONS,
            "Two-host measurement used different BacDive inputs")
    for host in HOSTS:
        value = holdings.get(f"{host}_measurement_sha256")
        require(isinstance(value, str) and SHA256.fullmatch(value), f"Invalid {host} measurement digest")
    require(holdings["m1_measurement_sha256"] != holdings["m5_measurement_sha256"],
            "Distinct host measurements must have separate digests")
    require(holdings["distinct_dois"] == len(holdings["resources"]), "Incomplete DOI resource index")


def body_records(records):
    selected = [item for item in records if item["kind"] in BODY]
    for item in selected:
        size = item.get("size_bytes")
        require(type(size) is int and size > 0, "Article body lacks a positive byte size")
        for key in ("record_sha256", "object_sha256"):
            value = item.get(key)
            require(isinstance(value, str) and SHA256.fullmatch(value), f"Article body lacks a valid {key}")
    return selected


def compare(worklist, holdings, selected_ordinal):
    """Preserve individual field witnesses and count each distinct original once."""
    cases = defaultdict(dict)
    for doi, entry in worklist["dois"].items():
        for binding in entry["field_bindings"]:
            ordinal = binding["ordinal"]
            if selected_ordinal is None or selected_ordinal == ordinal:
                cases[ordinal].setdefault(doi, []).append(binding)
    require(cases, "No selected field binding")
    keys = {doi for papers in cases.values() for doi in papers}
    bodies = {}
    empty = {host: [] for host in HOSTS}
    for doi in sorted(keys):
        observed = holdings["resources"].get(doi, empty)
        bodies[doi] = {host: body_records(observed[host]) for host in HOSTS}
    rows = {}
    for ordinal, bindings in sorted(cases.items()):
        available = {host: sorted(doi for doi in bindings if bodies[doi][host]) for host in HOSTS}
        available["either"] = sorted(set(available["m1"]) | set(available["m5"]))
        rows[str(ordinal)] = {"bindings_by_doi": bindings, "dois_with_body": available}
    summary = {}
    for host in (*HOSTS, "either"):
        sets = [row["dois_with_body"][host] for row in rows.values()]
        summary[host] = {
            "distinct_keys_with_body": len({doi for papers in sets for doi in papers}),
            "originals_with_any_cited_body": sum(bool(papers) for papers in sets),
            "originals_with_every_cited_body": sum(
                len(row["dois_with_body"][host]) == len(row["bindings_by_doi"]) for row in rows.values()
            ),
        }
    return {
        "case_index_sha256": worklist["case_index_sha256"], "originals": rows,
        "distinct_originals": len(rows), "distinct_field_linked_dois": len(keys),
        "host_summary": summary, "body_records_by_doi": bodies,
        "m1_body_dois_missing_on_m5": [doi for doi in bodies if bodies[doi]["m1"] and not bodies[doi]["m5"]],
        "field_dois_without_a_body_on_either": [doi for doi in bodies if not any(bodies[doi].values())],
        "scientific_assessments_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worklist", type=Path, required=True)
    parser.add_argument("--holdings", type=Path, required=True)
    parser.add_argument("--holdings-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    worklist = json.loads(checked_file(args.worklist, WORKLIST))
    holdings = json.loads(checked_file(args.holdings, args.holdings_sha256))
    validate_holdings(holdings)
    pins = {"worklist_sha256": WORKLIST, "holdings_sha256": args.holdings_sha256}
    pilot = {**pins, **compare(worklist, holdings, PILOT)}
    result = pilot
    if args.verified_pilot is not None:
        require(args.verified_pilot.read_bytes() == encoded(pilot), "Saved case pilot differs")
        result = {**pins, **compare(worklist, holdings, None)}
        require(result["originals"][str(PILOT)] == pilot["originals"][str(PILOT)], "Pilot original changed")
    raw = encoded(result)
    publish(args.out, raw, allow_identical=True)
    print(digest(raw), result["distinct_originals"], result["distinct_field_linked_dois"])


if __name__ == "__main__":
    main()
