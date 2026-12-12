"""Intersect the 771-case DOI table and endpoint supplement with dated host receipts.

2026-12-12. The input JSON maps the nine operand names below to local paths.
Pilot writes one verified two-host PDF control. Full reopens that control, then
writes a distinct-key TSV and a summary. No catalogue or network access.
"""

import argparse
import csv
import gzip
import io
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_citation_json_20261208 import load_artifact_json
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

PINS = {
    "case_table": "9f9ca59b4e482e5d391b5bf07bb94bb7ba1780c9f22bc394f64ab697bcf1fa6f",
    "case_summary": "fa17ea56833bfa8ed41d4cdd6ff25c2f436356c795d5b0bbced9f603735cc441",
    "endpoints": "095695caee1068fb81651eae08e02f40138dbebc0a7ccdd3af0a1339a89d5d0d",
    "native_roster": "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0",
    "resources": "388a8238a8c3bf61619a0a8476a4b156ca2b5ba0c763ecbea8829438eebc09aa",
    "native_m1": "19e16123b77791ce4e35e1b2dd75470701be48250a0ed4192dd5aae474f8a9e0",
    "native_m5": "013c01373f46e709705dd165bec344efb53d31addbc06b20ae25df4c3f9c206a",
    "external_m1": "fdeb46c82b91b5a96e019861466833c3bd0596e8328b8b3ab5fcbad74499acd5",
    "external_m5": "4346940089127d1e9e6b2057ed5853c245d8aa6b53200e8f6f86ed2bccb7a1c4",
}
HOSTS = ("m1", "m5")
ROLES = ("authored", "historical_only", "reported_only")
CONTROL = "10.1099/00207713-45-2-395"
CONTROL_PDF = "41ef634c157af2432ed896755de61ad96cf15dff0347e9e27773519d5ebf1e9d"
PILOT_SHA = "b61392a4d34965280c0bec1a16ce76777fd6e32ea690230188a9fa16fd729324"


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def pinned(path, expected):
    data = Path(path).read_bytes()
    check(digest(data) == expected, f"Input digest mismatch: {path}")
    return data


def doi_key(key):
    check(
        isinstance(key, str) and key == key.lower() and re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", key),
        f"Malformed DOI key: {key!r}",
    )
    return key


def distinct(keys):
    result = set()
    for key in keys:
        check(doi_key(key) not in result, f"Duplicate DOI key: {key}")
        result.add(key)
    return result


def select_cases(table, endpoints):
    rows = csv.DictReader(io.StringIO(gzip.decompress(table).decode()), delimiter="\t")
    counts = [f"{role}_any_saved_link" for role in ROLES] + [
        "direct_field_literal",
        "direct_field_work",
    ]
    standard = {}
    roster = set()
    for row in rows:
        key = doi_key(row["doi"])
        check(key not in roster, f"Duplicate case-table DOI: {key}")
        roster.add(key)
        values = {name: int(row[name]) for name in counts}
        check(min(values.values()) >= 0, "Invalid case count")
        if any(values[f"{role}_any_saved_link"] for role in ROLES):
            standard[key] = values
    ends = defaultdict(Counter)
    witnesses = set()
    for row in endpoints["rows"]:
        key = doi_key(row["doi_key"])
        witness = (row["ordinal"], row["field"], tuple(row["span"]))
        check(
            witness not in witnesses
            and row["on_roster"] is True
            and key in roster
            and row["has_standard_case_link"] is (key in standard)
            and row["census_role"] in ROLES,
            "Endpoint witness or scope mismatch",
        )
        witnesses.add(witness)
        ends[key][row["census_role"]] += 1
    check(
        len(roster) == 85133
        and len(standard) == 1251
        and len(ends) == 8
        and len(witnesses) == 12
        and len(standard.keys() | ends.keys()) == 1257,
        "Case or endpoint universe mismatch",
    )
    check(
        set(endpoints["endpoint_keys_with_standard_links"]) == standard.keys() & ends.keys()
        and set(endpoints["endpoint_keys_added_by_union"]) == ends.keys() - standard.keys(),
        "Endpoint partition mismatch",
    )
    return roster, standard, ends


def external_pairs(report, host, native, lookup_sha):
    check(
        report["node"] == host and report["table_sha256"] == lookup_sha,
        "Wrong external host or work table",
    )
    by_doi = {}
    for row in report["results"]:
        key = doi_key(row["doi"])
        check(
            key not in by_doi
            and re.fullmatch(r"[1-9][0-9]*", row["pmid"])
            and row["literal_overlap"] is (key in native),
            "Invalid external pair",
        )
        # The frozen selector measurements were all negative. Check both
        # selectors explicitly before allowing absence to become a measured zero.
        if host == "m1":
            check(row["doi_match"] is False and row["pmid_match"] is False, "Unexpected M1 match")
        else:
            check(
                row["doi_records"] == []
                and row["pmid_records"] == []
                and row["has_catalog_match"] is False,
                "Unexpected M5 match",
            )
        check(row["records"] == [], "Unexpected external resource")
        by_doi[key] = (row["pmid"], row["route"], row["source_spellings"])
    check(
        len(by_doi) == len({pair[0] for pair in by_doi.values()}) == 469
        and len(by_doi.keys() & native) == 7,
        "External scope mismatch",
    )
    return by_doi


def sources(paths):
    check(set(paths) == set(PINS), "Missing or unexpected operand")
    data = {name: pinned(paths[name], sha) for name, sha in PINS.items()}
    table = data.pop("case_table")
    native = distinct(gzip.decompress(data.pop("native_roster")).decode().splitlines())
    docs = {name: load_artifact_json(raw) for name, raw in data.items()}
    summary, ends, bound = (docs[n] for n in ("case_summary", "endpoints", "resources"))
    check(
        ends["inputs"]
        == {
            "coverage": PINS["case_table"],
            "summary": PINS["case_summary"],
            "case_index": summary["source_sha256"]["cases"],
        }
        and ends["originals_examined"] == summary["documented_originals"] == 771,
        "Unbound population inputs",
    )
    roster, standard, endpoints = select_cases(table, ends)
    check(
        bound["source_roster_sha256"] == PINS["native_roster"]
        and len(native) == 84671
        and set(bound["resources"]) <= native,
        "Unbound native roster",
    )
    external = {}
    times = {}
    for host in HOSTS:
        measured, paired = docs[f"native_{host}"], docs[f"external_{host}"]
        check(
            measured["host"] == host
            and measured["only_doi"] is None
            and measured["selected_roster_keys"] == len(native)
            and measured["roster_sha256"] == PINS["native_roster"]
            and bound[f"{host}_measurement_sha256"] == PINS[f"native_{host}"],
            "Unbound native measurement",
        )
        external[host] = external_pairs(paired, host, native, summary["source_sha256"]["lookup"])
        times[host] = {"native": measured["finished"], "external": paired["catalog_finished_utc"]}
    check(external["m1"] == external["m5"], "External pair or attribution differs between hosts")
    check(roster == native | external["m1"].keys(), "Unmeasured lookup scope")
    return standard, endpoints, native, external["m1"], bound["resources"], times


def work_row(key, standard, ends, native, external, resources, times):
    literal = key in native
    result = {"doi": key, "standard_link": int(key in standard), "endpoint_link": int(key in ends)}
    for role in ROLES:
        name = f"{role}_any_saved_link"
        result[name] = standard.get(key, {}).get(name, 0)
        result[f"{role}_endpoint_mentions"] = ends.get(key, {}).get(role, 0)
    for name in ("direct_field_literal", "direct_field_work"):
        result[name] = standard.get(key, {}).get(name, 0)
    result["native_key"] = int(literal)
    result["external_pair_pmid"] = external[key][0] if key in external else ""
    result["external_route"] = external[key][1] if key in external else ""
    for host in HOSTS:
        objects = resources[key][host] if key in resources else []
        result[f"{host}_verified"] = int(bool(objects))
        result[f"{host}_body"] = int(any(o["kind"] in ("pdf", "fulltext") for o in objects))
        result[f"{host}_observation_utc"] = times[host]["native" if literal else "external"]
        result[f"{host}_native_scan_verified"] = (
            result[f"{host}_verified"] if literal else "unknown"
        )
    return result


def control(inputs):
    row = work_row(CONTROL, *inputs)
    objects = inputs[4][CONTROL]
    for host in HOSTS:
        check(
            row["endpoint_link"] == row["standard_link"] == row[f"{host}_body"] == 1
            and any(
                o["kind"] == "pdf"
                and o["object_sha256"] == CONTROL_PDF
                and o["size_bytes"] == 425665
                for o in objects[host]
            ),
            "Positive control failed",
        )
    return encoded({"row": row, "objects": objects, "source_sha256": PINS})


def full(inputs, pilot, out):
    check(pilot == control(inputs), "Saved positive pilot differs")
    standard, ends, native, external, _, times = inputs
    keys = standard.keys() | ends.keys()
    rows = [work_row(key, *inputs) for key in sorted(keys)]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, rows[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = stream.getvalue().encode()
    totals = {}
    for flag in ("verified", "body"):
        m1, m5 = ({row["doi"] for row in rows if row[f"{host}_{flag}"]} for host in HOSTS)
        totals[flag] = {"m1": len(m1), "m5": len(m5), "either": len(m1 | m5), "both": len(m1 & m5)}
    report = {
        "keys": len(rows),
        "standard": len(standard),
        "endpoints": len(ends),
        "overlap": len(ends.keys() & standard.keys()),
        "native": len(keys & native),
        "external_only": len(keys - native),
        "also_external": len(keys & native & external.keys()),
        "totals": totals,
        "observation_utc": times,
        "source_sha256": PINS,
        "pilot_sha256": digest(pilot),
        "works_sha256": digest(table),
    }
    save_once(out / "works.tsv", table)
    check((out / "works.tsv").read_bytes() == table, "Table readback failed")
    save_once(out / "full.json", encoded(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pilot_path = args.out / "pilot.json"
    saved = pinned(pilot_path, PILOT_SHA) if args.phase == "full" else None
    inputs = sources(load_artifact_json(args.inputs.read_bytes()))
    if args.phase == "pilot":
        save_once(pilot_path, control(inputs))
    else:
        full(inputs, saved, args.out)


if __name__ == "__main__":
    main()
