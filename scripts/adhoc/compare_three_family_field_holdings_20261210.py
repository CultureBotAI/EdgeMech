"""Compare direct BacDive citations across three frozen trait families, 2026-12-10.

Inputs are the complete #699, #619 and #763 source reports, the typed DOI roster,
and a digest-pinned two-host holdings report. Write a private canary or a verified aggregate.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import (
    HOSTS,
    ROSTER,
    SHA256,
    body_records,
    validate_holdings,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PINS = {
    "shape": "b87d965b5944754eaab275bd1543499dfe7ffa0158200156f8b07af2d0002a0c",
    "gram": "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686",
    "motility": "cb3c46aec7d4968d69aec83297ea3b530ea2dde5f22527f406680d7901c06a34",
    "holdings": "0a3aafcc35e77a6cc8c3c7fcb619e234e44e70ca26f001016cbce638bb45b400",
    "roster": ROSTER,
}
COUNTS = {"shape": 15576, "gram": 15615, "motility": 14422}
COMPILATION = "10.1128/msphere.00237-17"
PILOT = 3451217
PILOT_LITERAL_KEYS_SHA256 = "edebe32efbcd388ec33157a5904c38907b14af33eb6285c2b3fc4edefeff8b8a"


def cases(family, report, ordinal):
    if family == "gram":
        rows = report["occurrences"]
    else:
        rows = report["rows"]
    require(len(rows) == COUNTS[family], "Incomplete family")
    for row in rows:
        n = row["row_number"] if family == "shape" else row["ordinal"]
        if ordinal is not None and n != ordinal:
            continue
        if family == "shape":
            links = row["links"]
            keys = [link["literal_doi"] for link in links]
            aliases = [dict(link) for link in links if link["status"] == "external_citation_identity_only"]
        else:
            keys = row["direct_doi_keys"]
            aliases = []
        require(len(keys) == len(set(keys)), "Repeated DOI within original")
        yield n, row["occurrence_id"], row["row_sha256"], set(keys), aliases


def host_partitions():
    return {host: dict.fromkeys(("no_body", "compilation_only", "other_only", "both"), 0)
            for host in (*HOSTS, "either")}


def measured_bodies(key, resources):
    if key not in resources:
        return {host: [] for host in HOSTS}
    return {host: body_records(resources[key][host]) for host in HOSTS}


def summarize(selected, bodies):
    key_set = set()
    hosts = host_partitions()
    citation_counts = Counter()
    for _, _, _, keys, _ in selected:
        key_set.update(keys)
        citation_counts[len(keys)] += 1
        available = {host: {key for key in keys if bodies.get(key, {}).get(host)} for host in HOSTS}
        available["either"] = available["m1"] | available["m5"]
        for host, held in available.items():
            if COMPILATION in held:
                category = "both" if len(held) > 1 else "compilation_only"
            else:
                category = "other_only" if held else "no_body"
            hosts[host][category] += 1
    for host, counts in hosts.items():
        counts["any_body"] = len(selected) - counts["no_body"]
        counts["any_other_body"] = counts["other_only"] + counts["both"]
        counts["distinct_body_keys"] = sum(
            any(bodies[key].values()) if host == "either" else bool(bodies[key][host])
            for key in key_set & bodies.keys()
        )
    return {"originals": len(selected), "with_literal_field_doi": len(selected) - citation_counts[0],
            "distinct_literal_keys": len(key_set), "original_doi_pairs": sum(k * v for k, v in citation_counts.items()),
            "count_by_number_of_literal_keys": dict(sorted(citation_counts.items())), "host_partitions": hosts}


def compare(families, roster, holdings):
    slots = set()
    identities = set()
    source_keys = {}
    external = []
    for family, rows in families.items():
        keys = set()
        for n, oid, row_sha, direct, aliases in rows:
            require(type(n) is int and n > 0 and oid.startswith("urn:kg-microbe:occurrence:v1:")
                    and SHA256.fullmatch(oid.removeprefix("urn:kg-microbe:occurrence:v1:"))
                    and SHA256.fullmatch(row_sha), "Invalid physical identity")
            require(n not in slots and oid not in identities, "Duplicate occurrence across or within families")
            slots.add(n)
            identities.add(oid)
            require(direct <= roster, "Literal DOI outside measured holdings roster")
            keys.update(direct)
            for link in aliases:
                indexed = link["external_indexed_doi"]
                external.append({"ordinal": n, "occurrence_id": oid, "row_sha256": row_sha, **link,
                                 "external_key_on_measured_roster": indexed in roster,
                                 "external_key_bodies": measured_bodies(indexed, holdings["resources"])
                                 if indexed in roster else None})
        source_keys[family] = keys
    union = set.union(*source_keys.values())
    body_map = {}
    groups = defaultdict(list)
    for key in sorted(union):
        groups["+".join(family for family, members in source_keys.items() if key in members)].append(key)
        records = measured_bodies(key, holdings["resources"])
        if any(records.values()):
            body_map[key] = records
    all_rows = [row for members in families.values() for row in members]
    inclusive = {"+".join(combo): len(set.intersection(*(source_keys[f] for f in combo)))
                 for size in (2, 3) for combo in combinations(families, size)}
    return {"family_summary": {family: summarize(rows, body_map) for family, rows in families.items()},
            "combined": summarize(all_rows, body_map), "literal_keys_by_exact_family_membership": dict(groups),
            "inclusive_literal_key_intersections": inclusive, "source_reported_external_shape_identifications": external,
            "located_body_records_by_literal_doi": body_map}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINS, "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--holdings-sha256", default=PINS["holdings"],
                        help="SHA-256 of the measured holdings report (defaults to December 10 at 18:00 UTC)")
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    roster = set(gzip.decompress(checked_file(args.roster, ROSTER)).decode().splitlines())
    require(len(roster) == 84671, "Incomplete holdings roster")
    pins = {**PINS, "holdings": args.holdings_sha256}
    holdings = json.loads(checked_file(args.holdings, pins["holdings"]))
    validate_holdings(holdings)
    families = {}
    for family in COUNTS:
        raw = checked_file(getattr(args, family), PINS[family])
        families[family] = list(cases(family, json.loads(gzip.decompress(raw)), None if args.verified_pilot else PILOT))
    pilot_rows = {name: [r for r in rows if r[0] == PILOT] for name, rows in families.items()}
    require([row[0] for rows in pilot_rows.values() for row in rows] == [PILOT], "Pilot occurrence differs")
    _, oid, row_sha, keys, _ = pilot_rows["shape"][0]
    require(digest(encoded(sorted(keys))) == PILOT_LITERAL_KEYS_SHA256, "Pilot field link differs")
    pilot_identity = {"ordinal": PILOT, "occurrence_id": oid, "row_sha256": row_sha, "literal_keys": sorted(keys)}
    common = {"inputs": pins, "pilot_original": pilot_identity, "compilation": COMPILATION,
              "scientific_assessments_added": 0, "calibration_credit_added": 0, "production_credit_added": 0}
    pilot = {**common, **compare(pilot_rows, roster, holdings)}
    result = pilot
    if args.verified_pilot is not None:
        require(args.verified_pilot.read_bytes() == encoded(pilot), "Persisted one-original pilot differs")
        result = {**common, **compare(families, roster, holdings), "pilot_sha256": digest(encoded(pilot))}
    raw = encoded(result)
    publish(args.out, raw, allow_identical=True)
    print(digest(raw), result["combined"]["originals"], result["combined"]["distinct_literal_keys"])


if __name__ == "__main__":
    main()
