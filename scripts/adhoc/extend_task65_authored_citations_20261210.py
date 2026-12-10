"""Extend #719 with the five independently enrolled Task65 originals (#722), 2026-12-10.

Read frozen physical edges and the reviewed BacDive catalogue. Preserve predecessor
files and the separate #720 native-row report. Produce a private portable index.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_occurrence_doi_identities_20261210 import attach_identities, load_identities
from bacdive_private_report_20261210 import publish
from extend_authored_citation_index_20261210 import IDENTITY, add_keys, compare_keys, require
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import encoded, prepare_output_directory

ANCESTOR = "4c1e5b8e9b629cf62a43636ee9e713ac5f1856ce140ee160a0c03c7a42787846"
ANCESTOR_MANIFEST = "7c73035102979b37ab746da70299e3a72a6117e2edcc86390bd5f41e0730f457"
CENSUS_RECEIPT = "6bd35c5464533a9476bb0da8bc68a1d3c597133c962096c5b153b7b88a3988d7"
ENROLLMENT = "37c364d97fda5ad9bbc2fe7a3138b1ed1f1ccb43cb5356653df7e9dc877bddf6"
NATIVE = "2f70b936cce43de680e5c3cffd631afeaccaa84bc05ff474f7bf023a2ea8f5bf"
PILOT = 3278882
REPORTS = {
    295096: "5e06bbd09a9731426376d1b541b2c6fc8a081cbdd923645bffdd34440742f0e0",
    295101: "c3263b8004c896ffa95399ab8b46996790afd824fb996318951d9e619ccd65fc",
    295121: "3469e48fdd391f10a0987240051352c7a2e12e4cbfe64d72e7507707dfdcea53",
    295128: "9767a4a41378150e18790b4de1b444ec8e167c3acb58555cddb4d1ac6228d952",
    PILOT: "0bc07dba950fb3f70a2ceae4a19f4de1b8aabe359c9b0ef93435068faac501b6",
}


def identity(row):
    return tuple(row[k] for k in IDENTITY)


def count_owner(counts, records):
    """Count each original once, independent of optional predecessor index fields."""
    counts["with_selected_raw_record"] += int(bool(records))
    counts["with_acquisition_key"] += int(any(
        m.get("identity", {}).get("acquisition_doi") for r in records for m in r["doi_occurrences"]
    ))


def direct_owner(counts, report):
    count_owner(counts, [r for strain in report["strains"] for r in strain["records"]])


def enroll(receipt, previous):
    old = {r["ordinal"]: identity(r) for r in previous}
    require(len(old) == len(previous) == 186, "Duplicate previous original")
    new = {}
    for row in receipt["rows"]:
        n = row["ordinal"]
        if n in old:
            require(identity(row) == old[n], "Census changed a previous identity")
            continue
        require(n not in new and row["eligible"] is True and row["already_observed"] is False
                and row["historical_overlap"] is False and row["frozen_overlap"] is False,
                "Invalid new original")
        new[n] = identity(row)
    require(set(new) == set(REPORTS) and receipt["observed_authored_across_hosts"] == 191
            and receipt["new_publicly_attested_originals"] == 5, "Unexpected Task65 release cohort")
    return "".join(f"{n}\t{oid}\t{sha}\n" for n, oid, sha in sorted(new.values())).encode()


def native_comparison(native, direct, acquisitions, direct_counts):
    unresolved = {r["ordinal"]: r for r in direct if r["record_resolution"] == "no_explicit_locator"}
    identifiers = set()
    counts = Counter()
    for r in native["rows"]:
        require(r["ordinal"] in unresolved and identity(r) == identity(unresolved[r["ordinal"]]),
                "Native row does not bind an unresolved direct original")
        del unresolved[r["ordinal"]]
        owners = r["citation_records"]
        keys = {m["identity"]["acquisition_doi"] for rec in owners for m in rec["doi_occurrences"]
                if "acquisition_doi" in m.get("identity", {})}
        count_owner(counts, owners)
        identifiers.update(keys)
    return {
        "source_file": "microbedecoder-record-citations.json", "source_sha256": NATIVE,
        "tested_earlier_unresolved_originals": len(native["rows"]), "original_counts": dict(counts),
        "union_original_counts": dict(direct_counts + counts),
        "distinct_native_acquisition": len(identifiers), "shared_with_current_direct": len(identifiers & acquisitions),
        "additional_to_current_direct": sorted(identifiers - acquisitions), "distinct_acquisition_in_union":
        len(identifiers | acquisitions),
    }


def publish_bytes(out, name, data, pins):
    publish(out / name, data, allow_identical=True)
    pins[name] = digest(data)


def run(args):
    root, out = args.evidence, args.out
    base = root / "authored-citation-successor-186-20261210/final"
    ancestor = json.loads(checked(base / "index-186.json", ANCESTOR))
    previous = ancestor["rows"]
    if args.enrollment:
        enrolled = checked(args.enrollment, ENROLLMENT)
    else:
        census = root / "native-local-unreconciled-finals-20261210/authorship-task65-five-446.json"
        enrolled = enroll(json.loads(checked(census, CENSUS_RECEIPT)), previous)
        require(digest(enrolled) == ENROLLMENT, "Physical census and portable enrollment differ")
    members = {}
    for line in enrolled.decode().splitlines():
        n, oid, sha = line.split("\t")
        members[int(n)] = (oid, sha)
    prepare_output_directory(out)
    if args.phase == "full":
        checked(out / f"case-{PILOT}.json", REPORTS[PILOT])
    pins = {}
    fresh_keys = defaultdict(set)
    fresh_counts = Counter()
    publish_bytes(out, "enrollment-five.tsv", enrolled, pins)
    identifiers = load_identities(root / "bacdive-99-reuse-check-20261210/integrated-full.json.gz",
                                 root / "bacdive-nlm-deleted-pmids-20261210/full-700.json")
    additions = []
    with open_lookup(args.census, root / "selected-review-scope-v1", root / "doi-full.sqlite",
                     root / "doi-full-readback-v2.json") as reader:
        for n in ([PILOT] if args.phase == "canary" else sorted(members)):
            oid, sha = members[n]
            report = reader.lookup(n, oid)
            require(identity(report) == (n, oid, sha) and report["scope_disposition"] == "eligible",
                    "Actual release identity differs")
            attach_identities(report, *identifiers)
            payload = encoded(report)
            require(digest(payload) == REPORTS[n], "Source report differs from the retained #704 output")
            name = f"case-{n}.json"
            publish_bytes(out, name, payload, pins)
            add_keys(fresh_keys, report)
            direct_owner(fresh_counts, report)
            additions.append(dict(ordinal=n, occurrence_id=oid, row_sha256=sha, file=name,
                                  report_sha256=digest(payload), record_resolution=report["record_resolution"]))
    if args.phase == "canary":
        return pins[f"case-{PILOT}.json"]

    manifest = checked(base / "SHA256SUMS", ANCESTOR_MANIFEST)
    base_pins = {}
    for line in manifest.decode().splitlines():
        expected, name = line.split("  ")
        require(Path(name).name == name and name not in pins and name not in base_pins,
                "Unsafe or overlapping predecessor path")
        data = checked(base / name, expected)
        publish_bytes(out, name, data, pins)
        base_pins[name] = expected
    publish_bytes(out, "SHA256SUMS-186", manifest, pins)
    prior_keys = defaultdict(set)
    prior_counts = Counter()
    for row in previous:
        require(base_pins.get(row["file"]) == row["report_sha256"], "Predecessor report is unbound")
        report = json.loads(checked(out / row["file"], row["report_sha256"]))
        require(identity(report) == identity(row), "Predecessor physical identity differs")
        add_keys(prior_keys, report)
        direct_owner(prior_counts, report)
    direct_rows = previous + additions
    require(len({r["ordinal"] for r in direct_rows}) == len({r["occurrence_id"] for r in direct_rows}) == 191,
            "Overlapping Task65 originals")
    source = checked(root / "authored-task65-citations-191-20261210/microbedecoder-record-citations.json", NATIVE)
    publish_bytes(out, "microbedecoder-record-citations.json", source, pins)
    counts = prior_counts + fresh_counts
    separate = native_comparison(json.loads(source), direct_rows,
                                 prior_keys["acquisition_doi"] | fresh_keys["acquisition_doi"], counts)
    publish_bytes(out, "comparison-to-microbedecoder.json", encoded(separate), pins)
    index = dict(format="edgemech-authored-direct-citations-191/v1", predecessor_file="index-186.json",
                 predecessor_sha256=ANCESTOR, predecessor_manifest_sha256=ANCESTOR_MANIFEST,
                 enrollment_sha256=ENROLLMENT, census_sha256=CENSUS_RECEIPT, total=191,
                 rows=direct_rows, direct_resolution_counts=dict(Counter(r["record_resolution"] for r in direct_rows)),
                 direct_original_counts=dict(previous=dict(prior_counts), addition=dict(fresh_counts), combined=dict(counts)),
                 key_counts=compare_keys(prior_keys, fresh_keys), separate_route_file="comparison-to-microbedecoder.json",
                 scientific_review_credit=0)
    publish_bytes(out, "index-191.json", encoded(index), pins)
    checks = "".join(f"{sha}  {name}\n" for name, sha in sorted(pins.items())).encode()
    publish(out / "SHA256SUMS", checks, allow_identical=True)
    return pins["index-191.json"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("evidence", "census", "out"):
        parser.add_argument("--" + k, required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    parser.add_argument("--enrollment", type=Path, help="Portable, digest-pinned five-row identity list")
    print(run(parser.parse_args()))
