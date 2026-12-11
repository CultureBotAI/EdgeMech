"""Find field-source DOIs with held article bodies outside the 221-case worklist.

Use the private nine-family union (#870), prior worklist (#860), Task93
field attachments, and the two December 10 23:00 host measurements. 2026-12-11.
"""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import HOSTS, ROSTER, body_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "10.1099/ijs.0.65593-0"
SNAPSHOTS = "library-bacdive-availability-2300-20261210"
PINS = {
    "bacdive-nine-family-source-union-20261211/full.json": "e28d3ef2572964c43b24e505bfb8376e790d8a82701b989f83945b4e3b7c0375",
    "authored-field-worklist-209-20261211/handoff-v2/full-209.json": "d56648684d335973e37eefdaa10061575b58f30593f08c71daf8b424c06f5e14",
    "task93-twelve-citation-attachments-20261211/direct-field-parents.tsv": "d52c5a272bac0d74650c90cbd76094a7a745eb43a1009259def055cc317a9517",
    f"{SNAPSHOTS}/m1-full.json": "8288679cc765bf9a091737cd02bccc603b4ae7a0c1d041e2d3231ed406ec57b7",
    f"{SNAPSHOTS}/m5-full.json": "8f02b54d5a4ad45695dbf3f93ed116ef90f5d0b0e96f1736615a9fbfbc53cfd1",
}


def read_inputs(root):
    union, prior, delta, m1, m5 = [checked_file(root / p, sha) for p, sha in PINS.items()]
    bindings = json.loads(prior)["worklist"]["dois"]
    authored = {doi for doi, data in bindings.items() if data["field_bindings"]}
    extra = [
        row
        for row in csv.DictReader(delta.decode().splitlines(), delimiter="\t")
        if row["typed_field_doi"]
    ]
    require(
        len({row["ordinal"] for row in extra}) == len(extra) == 11,
        "Expected eleven distinct field-bound Task93 originals",
    )
    authored.update(row["typed_field_doi"] for row in extra)
    require(len(bindings) == 301 and len(authored) == 36, "Authored DOI denominator changed")
    return json.loads(union)["keys"], authored, dict(m1=json.loads(m1), m5=json.loads(m5))


def held_by_doi(doc, host):
    require(
        doc["host"] == host
        and doc["only_doi"] is None
        and doc["roster_sha256"] == ROSTER
        and doc["selected_roster_keys"] == 84671,
        "Incomplete or misidentified host audit",
    )
    rows = [row for row in doc["objects"] if row["state"] == "verified_local_bytes"]
    out = defaultdict(list)
    for row in body_records(rows):
        for doi in row["matching_dois"]:
            out[doi].append(row)
    return out


def check_m1_record(library, doi, item):
    identity = item["record_sha256"]
    record = json.loads(checked_file(library / "records" / f"{identity}.json", identity))
    sha = item["object_sha256"]
    payload = checked_file(library / "objects" / "sha256" / sha[:2] / sha, sha)
    require(
        "doi:" + doi in [i.lower() for i in record["identifiers"]]
        and record["kind"] == item["kind"]
        and record["object_sha256"] == sha
        and record["size_bytes"] == item["size_bytes"] == len(payload),
        "M1 canonical record, body or DOI differs from snapshot",
    )


def select(keys, authored, holdings, library, only=None):
    found = {}
    for doi in sorted(
        ({only} if only else set.union(*(set(h) for h in holdings.values()))) - authored
    ):
        families = {
            family: row["direct_or_single"]
            for family, row in keys.get(doi, {}).items()
            if row.get("direct_or_single", 0) > 0
        }
        records = {host: holdings[host].get(doi, []) for host in HOSTS}
        if families and any(records.values()):
            for item in records["m1"]:
                check_m1_record(library, doi, item)
            found[doi] = {"direct_or_single_by_family": families, "verified_body_records": records}
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--m1-library", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    keys, authored, snapshots = read_inputs(args.root)
    holdings = {host: held_by_doi(doc, host) for host, doc in snapshots.items()}
    common = {
        "input_sha256": PINS,
        "authored_literal_field_doi_count": len(authored),
        "host_measurement_end": {h: doc["finished"] for h, doc in snapshots.items()},
        "scientific_assessments_added": 0,
    }
    pilot = select(keys, authored, holdings, args.m1_library, only=PILOT)
    require(
        pilot[PILOT]["direct_or_single_by_family"] == {"motility": 1}
        and pilot[PILOT]["verified_body_records"]["m1"],
        "Genuine pilot differs",
    )
    one = encoded({**common, "sources": pilot})
    if args.verified_pilot is None:
        raw = one
    else:
        require(args.verified_pilot.read_bytes() == one, "Persisted pilot differs")
        rows = select(keys, authored, holdings, args.m1_library)
        require(rows[PILOT] == pilot[PILOT], "Expanded control differs")
        raw = encoded({**common, "sources": rows, "verified_pilot_sha256": digest(one)})
    publish(args.out, raw, allow_identical=True)
    print(digest(raw))


if __name__ == "__main__":
    main()
