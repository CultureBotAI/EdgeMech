"""Attach frozen BacDive record citations to the 167 originals counted in #701.

Inputs: three private census receipts, frozen release and scope, raw DOI catalogue,
and #704 DOI identity sources. Outputs: private per-original reports and an index.
This retrospective evidence preparation does not change any scientific verdict.
December 10, 2026.
"""

import argparse
import json
import os
import stat
from collections import Counter
from pathlib import Path

from bacdive_occurrence_doi_identities_20261210 import attach_identities, load_identities
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup

RECEIPTS = {
    "authored-source-coverage-20261210/full.json":
        "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce",
    "m5-native-task50-51-roster-20261210/pilot-frozen.json":
        "1f8c92f7e5599755fc4b77533b7eae8f6851cb372acb5e506fe4397c376a38f7",
    "native-local-task52-check-20261210/compare-task52-three-706.json":
        "0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4",
}
ENROLLMENT_SHA = "f25b4c99a6959c3be63e3cd167ddb0f7126229794da40b5cd6d40ffd6be908b0"


def authored(root):
    by_ordinal = {}
    for path, sha in RECEIPTS.items():
        for row in json.loads(checked(root / path, sha))["rows"]:
            identity = (row["occurrence_id"], row["row_sha256"])
            if by_ordinal.setdefault(row["ordinal"], identity) != identity:
                raise ValueError("Conflicting identity in the authored census")
    if len(by_ordinal) != 167 or len({item[0] for item in by_ordinal.values()}) != 167:
        raise ValueError("Unexpected number of distinct originals")
    return by_ordinal


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def prepare_output_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.geteuid():
        raise ValueError("Expected an owned, private mode-0700 output directory")


def replay(args):
    if args.enrollment:
        roster = checked(args.enrollment, ENROLLMENT_SHA)
        cohort = {r["ordinal"]: (r["occurrence_id"], r["row_sha256"]) for r in json.loads(roster)}
    else:
        cohort = authored(args.root)
        members = [{"ordinal": n, "occurrence_id": oid, "row_sha256": sha}
                   for n, (oid, sha) in sorted(cohort.items())]
        roster = (json.dumps(members, sort_keys=True, separators=(",", ":")) + "\n").encode()
        if digest(roster) != ENROLLMENT_SHA:
            raise ValueError("Census receipts differ from the accepted 167 physical identities")
    ordinals = sorted(cohort) if args.ordinal is None else [args.ordinal]
    if args.ordinal is not None and args.ordinal not in cohort:
        raise ValueError("Requested ordinal outside the 167-original census")
    identities = load_identities(args.doi_identities, args.pmid_dispositions)
    prepare_output_directory(args.out)
    publish(args.out / "enrollment-167.json", roster, allow_identical=True)
    rows = []
    unique_mentions = set()
    acquisition_dois = set()
    dataset_dois = set()
    statuses = Counter()
    roles = Counter()
    with open_lookup(args.census, args.scope, args.catalog, args.verifier_receipt) as reader:
        for ordinal in ordinals:
            occurrence, row_sha = cohort[ordinal]
            report = reader.lookup(ordinal, occurrence)
            if report["row_sha256"] != row_sha:
                raise ValueError(f"Review and physical graph row differ at {ordinal}")
            attach_identities(report, *identities)
            data = encoded(report)
            path = args.out / f"case-{ordinal}.json"
            publish(path, data, allow_identical=True)
            local_roles = Counter()
            local_acquisitions = set()
            local_datasets = set()
            for strain in report["strains"]:
                for record in strain["records"]:
                    for mention in record["doi_occurrences"]:
                        role = mention["role"]
                        local_roles[role] += 1
                        unique_mentions.add((mention["pointer"], tuple(mention["character_span"]), role))
                        identity = mention.get("identity", {})
                        if "acquisition_doi" in identity:
                            local_acquisitions.add(identity["acquisition_doi"])
                        if "dataset_doi" in identity:
                            local_datasets.add(identity["dataset_doi"])
            acquisition_dois.update(local_acquisitions)
            dataset_dois.update(local_datasets)
            statuses[report["record_resolution"]] += 1
            roles.update(local_roles)
            rows.append({"ordinal": ordinal, "occurrence_id": occurrence, "row_sha256": row_sha,
                         "file": path.name, "report_sha256": digest(data),
                         "record_resolution": report["record_resolution"], "mention_occurrences": dict(local_roles),
                         "distinct_typed_acquisition_dois": len(local_acquisitions),
                         "distinct_typed_dataset_dois": len(local_datasets)})
    index = {"format": "edgemech-authored-bacdive-explicit-citations/v1", "source_receipts": RECEIPTS,
             "enrollment_sha256": ENROLLMENT_SHA,
             "census_originals": len(cohort), "selected": len(rows), "rows": rows,
             "record_resolution_counts": dict(statuses), "mention_incidences_by_role": dict(roles),
             "distinct_raw_mentions_by_role": dict(Counter(role for _, _, role in unique_mentions)),
             "distinct_typed_acquisition_dois": len(acquisition_dois),
             "distinct_typed_dataset_dois": len(dataset_dois),
             "originals_with_typed_acquisition_dois": sum(r["distinct_typed_acquisition_dois"] > 0 for r in rows),
             "coverage_extent": "explicit release BacDive locators; record-wide citation leads",
             "scientific_review_credit": 0}
    path = args.out / ("index-full.json" if args.ordinal is None else f"index-{args.ordinal}.json")
    data = encoded(index)
    publish(path, data, allow_identical=True)
    return digest(data), len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path, help="Directory containing the three private census receipts")
    source.add_argument("--enrollment", type=Path, help="Verified ordinal, occurrence ID and physical row digest list")
    for name in ("census", "scope", "catalog", "verifier-receipt", "doi-identities", "pmid-dispositions", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    print(*replay(parser.parse_args()))
