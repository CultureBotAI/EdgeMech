"""Compare Task103 immediate field citations with saved M1/M5 holdings (2026-12-11).

Reads digest-pinned census, binding and catalogue files. Writes private JSON to
stdout for one original, or for the census after verifying the saved pilot.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

PILOT = 3221198
HOSTS = ("m1", "m5")
BODY = {"pdf", "fulltext"}
INPUTS = {
    "census": ("task103-census-236-20261211/handoff/authored-236.tsv",
               "7643dc6d4236e5c3cbd7223023abdd415ef3fd279aaa019f56df70cde09c0f2e"),
    "prior": ("authored-229-direct-field-text-20261211/bindings.tsv",
              "16db7ad0f429705ac8a4399bc4f14aeaf59357783d9fd1a3a5d14262ae8b2f5f"),
    "task101": ("task101-citation-attachment-230-20261211/verified/direct-addition.tsv",
                "321573115c16d52eeacb5fe45b3e00c9a797175ee165aadb68578f6f64fca4b2"),
    "task103": ("task103-citation-attachment-236-20261211/direct-additions.tsv",
                "422fa7dde7488fc75df7cee21aaf4454e72e4f8781b1ce5a113ece2e21c7da3a"),
    "roster": ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
               "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"),
    "m1": ("library-bacdive-availability-0900-20261211/m1-full.json",
           "525cb5787858068e978bb7f7617c42d4b7d7e2a3a5e6a8997223f41c6979d3ff"),
    "m5": ("library-bacdive-availability-0900-20261211/m5-full.json",
           "1d2072da88a06908b035bbcceb4b07d010b1e0c1b7a2207bd49687e4c36f322a"),
}


def read_inputs(root):
    data = {}
    for name, (relative, expected) in INPUTS.items():
        content = (root / relative).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"Changed input: {relative}")
        data[name] = content
    return data


def tsv(data):
    return csv.reader(io.StringIO(data.decode()), delimiter="\t")


def bindings(data, roster):
    census = set(tuple(row) for row in tsv(data["census"]))
    selected = []
    for source in ("prior", "task101", "task103"):
        for row in tsv(data[source]):
            if (tuple(row[:3]) not in census or row[7] not in roster or row[8] not in roster):
                raise ValueError(f"Unmatched case or DOI in {source}: {row[0]}")
            selected.append(tuple(row[:9]))
    if len(census) != 236 or len(selected) != len(set(selected)):
        raise ValueError("Census size or field-binding multiplicity differs")
    return selected


def host_availability(data, roster, wanted):
    by_work = {doi: {} for doi in wanted}
    observed = {}
    for host in HOSTS:
        report = json.loads(data[host])
        if (report["host"], report["roster_sha256"], report["selected_roster_keys"], report["only_doi"]) != (
                host, INPUTS["roster"][1], len(roster), None):
            raise ValueError(f"Unexpected measurement scope for {host}")
        observed[host] = report["finished"]
        matched = defaultdict(list)
        for obj in report["objects"]:
            if obj["state"] not in {"verified_local_bytes", "catalog_only"}:
                raise ValueError(f"Unknown catalogue state on {host}")
            for doi in wanted.intersection(obj["matching_dois"]):
                matched[doi].append({key: obj[key] for key in (
                    "state", "kind", "record_sha256", "object_sha256", "size_bytes")})
        for doi in wanted:
            by_work[doi][host] = matched[doi]
    return by_work, observed


def status(records):
    kinds = {r["kind"] for r in records if r["state"] == "verified_local_bytes"}
    if kinds & BODY:
        return "body"
    if "abstract" in kinds:
        return "abstract"
    if kinds:
        return "other_verified_bytes"
    return "catalog_only" if records else "no_matching_record"


def render(rows, data, roster):
    works = {row[8] for row in rows}
    by_work, observed = host_availability(data, roster, works)
    by_case = defaultdict(set)
    for row in rows:
        by_case[row[0]].add(row[8])
    summaries = {}
    for label, hosts in (("m1", ("m1",)), ("m5", ("m5",)), ("either", HOSTS)):
        statuses = {doi: status([entry for host in hosts for entry in by_work[doi][host]]) for doi in works}
        bodies = {doi for doi, extent in statuses.items() if extent == "body"}
        summaries[label] = {
            "works_by_best_available_payload": dict(sorted(Counter(statuses.values()).items())),
            "originals_with_any_cited_body": sum(bool(keys & bodies) for keys in by_case.values()),
            "originals_with_all_cited_bodies": sum(keys <= bodies for keys in by_case.values()),
            "bindings_to_a_work_with_a_body": sum(row[8] in bodies for row in rows),
        }
    return {
        "completed_host_measurements": observed, "input_sha256": {k: pin for k, (_, pin) in INPUTS.items()},
        "selected_originals": len(by_case), "selected_bindings": len(rows), "distinct_works": len(works),
        "binding_columns": ["ordinal", "occurrence_id", "row_sha256", "family", "field_pointer",
                            "reference_pointer", "reference_id", "literal_doi", "acquisition_work_doi"],
        "bindings": rows, "catalogue_records_by_work_doi": by_work, "availability": summaries,
    }


def encoded(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_root", type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    data = read_inputs(args.data_root)
    roster = set(gzip.decompress(data["roster"]).decode().splitlines())
    rows = bindings(data, roster)
    pilot = render([r for r in rows if int(r[0]) == PILOT], data, roster)
    if pilot["selected_bindings"] != 2 or pilot["distinct_works"] != 2:
        raise ValueError("Expected two separately cited works on the pilot")
    output = encoded(pilot)
    if args.verified_pilot:
        if args.verified_pilot.read_bytes() != output.encode():
            raise ValueError("Saved one-original control differs")
        full = render(rows, data, roster)
        if (full["selected_originals"], full["selected_bindings"], full["distinct_works"]) != (135, 137, 37):
            raise ValueError("Cumulative Task103 binding counts differ")
        output = encoded(full)
    print(output, end="")


if __name__ == "__main__":
    main()
