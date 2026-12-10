"""Cross-tabulate raw BacDive citation roles and archived Europe PMC access, 2026-12-10.

Consume the pinned #735 raw-reference assignments and #748 exact-pair report.
Produce aggregate DOI-key counts after reopening one field-linked OA/PDF canary.
"""

import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FIELDS = "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c"
MED = "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01"


def cross_tabulate(pairs, fields):
    by_doi = defaultdict(set)
    for pair in pairs:
        by_doi[pair["doi"]].add((pair["isOpenAccess"], pair["hasPDF"]))
    counts = {}
    for doi, flags in by_doi.items():
        roles = "+".join(sorted(fields[doi]))
        group = counts.setdefault(roles, dict(keys=0, open_access=0, has_pdf=0, both=0))
        group["keys"] += 1
        group["open_access"] += any(oa == "Y" for oa, _ in flags)
        group["has_pdf"] += any(pdf == "Y" for _, pdf in flags)
        group["both"] += ("Y", "Y") in flags
    return {"exact_pairs": len(pairs), "distinct_keys": len(by_doi), "raw_roles": counts}


def encode(report):
    return (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()


def pilot(key, pairs, fields):
    matched = [pair for pair in pairs if pair["doi"] == key]
    require(
        len(matched) == 1
        and fields[key].get("unique_field_link", 0) > 0
        and matched[0]["isOpenAccess"] == matched[0]["hasPDF"] == "Y",
        "Select one exact field-linked pair with both archived flags",
    )
    return {"pilot_doi": key, "source_sha256": [FIELDS, MED], **cross_tabulate(matched, fields)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("fields", "med", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-doi")
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    fields = json.loads(checked_file(args.fields, FIELDS))["doi_mention_counts"]
    data = json.loads(gzip.decompress(checked_file(args.med, MED)))
    pairs = data["pairs"]
    if args.one_doi is not None:
        report = pilot(args.one_doi, pairs, fields)
    else:
        retained = args.pilot.read_bytes()
        key = json.loads(retained)["pilot_doi"]
        require(
            retained == encode(pilot(key, pairs, fields)), "Pilot differs from authenticated inputs"
        )
        report = cross_tabulate(pairs, fields)
        require(report["exact_pairs"] == data["summary"]["exact_pairs"], "Exact pair count differs")
        require(
            report["distinct_keys"] == data["summary"]["distinct_dois"], "Exact DOI count differs"
        )
        report.update(pilot_sha256=digest(retained), source_sha256=[FIELDS, MED])
    publish(args.out, encode(report), allow_identical=True)


if __name__ == "__main__":
    main()
