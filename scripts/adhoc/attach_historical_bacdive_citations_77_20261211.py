"""Attach ordinary lookup reports to Task102's 77 historical-only BacDive rows.

Read the pinned 724 census, physical source receipts and reopened lookup pilot.
Write private per-original reports and a record-wide DOI index. 2026-12-11.
"""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest, open_lookup
from replay_authored_bacdive_citations_20261210 import encoded

PHYSICAL = "task101-census-230-20261211/full-230.json"
EXACT = "task102-census-233-20261211/handoff/exact-724.tsv"
AUTHORED = "task102-citation-attachment-233-20261211/case-index-233.tsv"
COVERAGE = "task102-source-coverage-724-20261211/source-coverage-724.json"
REUSABLE = "bacdive-level-one-source-pilot-20261211/one-original-lookup.json"
PINS = {
    PHYSICAL: "5ea4da4de4ca01845dcf12d6059d710ca34ab30f41d368b8a8a4fe1c8ad45fc6",
    EXACT: "af434612d17724cd409bcaa54861661f964c3280d3aac0cc1aa49aa35e5a7294",
    AUTHORED: "34fb3815ca55d76ad174fd17606aeee1368414f8beec27cd62c6b0c39b97c314",
    COVERAGE: "27d9c32c38f6e35b4fd8ab17eac69fdbecf8c80b2a4d79541e661d604d9edfff",
    REUSABLE: "e5e0233c7a802852d50cd65abe1b69be6bec98c60a5d68dc8643a2a988584a15",
}
PILOT = 7492
PILOT_REPORT = "2dccd10fc01fc9d2084206de74a8141f1c5c5461a0e8347ac7328e53f3738d1b"
RAW_ROLES = ("reference_doi", "bibliography_doi", "record_doi", "text_candidate")


def triple(row):
    return int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def enrollment(root):
    def source(key):
        return checked(root / key, PINS[key])

    exact = {}
    for line in source(EXACT).decode().splitlines():
        ordinal, urn, sha, role = line.split("\t")
        exact[int(ordinal), urn, sha] = role
    authored = {
        triple(r) for r in csv.DictReader(io.StringIO(source(AUTHORED).decode()), delimiter="\t")
    }
    if (
        len(exact) != 724
        or len(authored) != 233
        or authored
        != {t for t, role in exact.items() if role in {"authored", "authored_and_historical"}}
    ):
        raise ValueError("Authored index and census identities disagree")

    physical = json.loads(source(PHYSICAL))["rows"]
    coverage = json.loads(source(COVERAGE))
    current = physical + coverage["task102_rows"]
    if len(current) != 724 or {triple(r): r["role"] for r in current} != exact:
        raise ValueError("Physical source records and 724 census disagree")
    bacdive = [r for r in current if r["primary_knowledge_source"] == "infores:bacdive"]
    measured = coverage["sources"]["infores:bacdive"]
    both = {triple(r) for r in bacdive if r["historical_overlap"]} & authored
    counts = (
        len(bacdive),
        sum(triple(r) in authored for r in bacdive),
        sum(r["historical_overlap"] for r in bacdive),
        len(both),
    )
    if counts != (256, 179, 78, 1) or counts != tuple(
        measured[k]
        for k in ("documented_or_reported", "authored", "historical", "authored_and_historical")
    ):
        raise ValueError("Primary source population differs")
    selected = [r for r in bacdive if r["role"] == "historical_only"]
    if len(selected) != 77 or any(
        not r["historical_overlap"] or triple(r) in authored for r in selected
    ):
        raise ValueError("Historical-only scope differs")
    return sorted(selected, key=triple)


def raw_mentions(report):
    for strain in report["strains"]:
        for record in strain["records"]:
            yield from record["doi_occurrences"]


def role_summary(mentions):
    counts = Counter()
    keys = defaultdict(set)
    for mention in mentions:
        role = mention["role"]
        if role not in RAW_ROLES:
            raise ValueError("Unknown raw DOI role")
        counts[role] += 1
        if mention.get("normalized_doi"):
            keys[role].add(mention["normalized_doi"])
    return {
        "raw_mention_incidences": dict(counts),
        "distinct_normalized_keys_by_role": {k: sorted(v) for k, v in sorted(keys.items())},
        "distinct_normalized_keys": sorted(set().union(*keys.values())),
    }


def run(root, census, pilot_path, out):
    rows = enrollment(root)
    pilot_bytes = checked(pilot_path, PILOT_REPORT)
    pilot = json.loads(pilot_bytes)
    if (
        triple(pilot) != triple(rows[0])
        or pilot["ordinal"] != PILOT
        or pilot["scope_disposition"] != "eligible"
    ):
        raise ValueError("Saved pilot and physical roster disagree")
    reused_bytes = checked(root / REUSABLE, PINS[REUSABLE])
    reused = json.loads(reused_bytes)
    if reused["ordinal"] != 3059063:
        raise ValueError("Different reuse candidate")
    folder = out / "lookups"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    entries = []
    mentions = []
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        for row in rows:
            ordinal, urn, _ = triple(row)
            path = folder / f"{ordinal}.json"
            mode = "reopened_pilot" if ordinal == PILOT else "ordinary_replay"
            if ordinal == PILOT:
                report, data = pilot, pilot_bytes
            else:
                report = reader.lookup(ordinal, urn)
                data = encoded(report)
                if ordinal == reused["ordinal"]:
                    if report != reused:
                        raise ValueError("Cached report differs from ordinary replay")
                    data, mode = reused_bytes, "verified_cached_bytes"
            if (
                report["scope_disposition"] != "eligible"
                or triple(report) != triple(row)
                or report["census_partition_sha256"] != row["census_partition_sha256"]
            ):
                raise ValueError("Physical identity, scope or partition mismatch")
            publish(path, data, allow_identical=True)
            case_mentions = list(raw_mentions(report))
            mentions.extend(case_mentions)
            entries.append(
                {
                    "ordinal": ordinal,
                    "occurrence_id": urn,
                    "row_sha256": row["row_sha256"],
                    "report_path": str(path.relative_to(out)),
                    "report_sha256": digest(data),
                    "mode": mode,
                    "record_resolution": report["record_resolution"],
                    **role_summary(case_mentions),
                }
            )
    index = {
        "inputs": PINS,
        "pilot_report": PILOT_REPORT,
        "originals": entries,
        "resolution_counts": dict(Counter(r["record_resolution"] for r in entries)),
        "role_scope": "Record-wide raw DOI leads for explicit eligible release BacDive locators.",
        "scientific_reviews_added": 0,
        **role_summary(mentions),
    }
    publish(out / "index-77.json", encoded(index), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "census", "pilot-report", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.census, args.pilot_report, args.out)
