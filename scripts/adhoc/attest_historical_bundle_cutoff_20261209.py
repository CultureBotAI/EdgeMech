"""Bind the #224 historical decisions to dated Git evidence and release ordinals, 2026-12-09.

Inputs: existing #308 crosswalks, canonical private bundles, release census, scope
bitmaps, and GitHub's PR 59 merge record. Output: immutable private provenance JSON.
"""

import argparse
import json
import subprocess
import zlib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from reconcile_historical_candidate_origins_20261209 import WAVES
from verify_historical_quote_release_20261209 import (
    BUNDLE_SHA,
    CENSUS_SHA,
    MEMBER_SHA,
    SOURCE_SHA,
    pinned,
    require,
)

CUTOFF = "2026-11-20T05:26:45Z"
COMMIT = "787fb794ca8e5ee8d415bbbacbb5075680628ef1"
MERGE = "10e95c99f5b3cd2279e4abe458dd7b14ea6433ea"
MR = "docs/validation/chemical-scope-metadata-20261110.md"
VIEW = "10ca5595dece2b4840849b7e37ec7185faaedf0e9e5ae434021e5d3be681d26a"
GITHUB = "e06e8b177ed42e451be4016e670fc221d1db95dae9f62ad0aea34803026c46cf"
PROJECTIONS = "b44bc5ef4e339c7b33056c3eaa269017f3f5a3fae79190720b3432326513df93"
QUOTES = "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
LEDGER_NAME = (
    "full-snapshot-review-ledger-20261109/full-snapshot-17637435-review-ledger-manifest.json"
)
MEMBER = "merged-kg_edges.tsv"
NAMES = {
    116: "wave2_unavailable_evidence_export",
    120: "wave3_incompatible_scope",
    357: "wave4_all_remaining_cohorts",
}


def doc(path, sha):
    return json.loads(pinned(path, sha))


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def check_time(value):
    at = datetime.fromisoformat(value)
    require(
        at.tzinfo is not None and at < datetime.fromisoformat(CUTOFF), "Evidence is not pre-cutoff"
    )


def dated_source(repo, record):
    service = doc(record, GITHUB)
    require(
        service["merged"] and service["merge_commit_sha"] == MERGE and service["number"] == 59,
        "Unexpected GitHub merge",
    )
    check_time(service["merged_at"])
    git(repo, "merge-base", "--is-ancestor", COMMIT, MERGE)
    versions = {}
    for sha in (COMMIT, MERGE):
        when = git(repo, "show", "-s", "--format=%cI", sha)
        check_time(when)
        locator = sha + ":" + MR
        lines = set(git(repo, "show", locator).splitlines())
        for file, pin in (
            ("review-coverage-chemical-scope-v3-20261110.json", VIEW),
            ("chemical-scope-full-v3-20261110/bundle.json", BUNDLE_SHA),
        ):
            require(
                f"| `workspace/{file}` | `{pin}` |" in lines, "Digest absent from dated evidence"
            )
        versions[sha] = {"document_blob": git(repo, "rev-parse", locator), "committed_at": when}
    return {
        "github_pr": service,
        "git_document_versions": versions,
        "github_projection_sha256": GITHUB,
        "git_document": MR,
        "cutoff": CUTOFF,
    }


def wave_rows(number, workspace, coverage, ledger, crosswalk, first):
    key = NAMES[number]
    historic = coverage["legacy_disposition_coverage"]["waves"][key]
    sha = historic["bundle_sha256"]
    require(ledger["waves"][key]["bundle_sha256"] == sha, "Attested bundle differs from ledger")
    root, receipt_sha = WAVES[number]
    receipt = doc(workspace / root / "campaign-verification-receipt.json", receipt_sha)
    require(
        crosswalk["wave_receipts_sha256"][str(number)] == receipt_sha
        and receipt["authoritative_full_bundle_sha256"] == sha,
        "Projection and canonical wave differ",
    )
    bundle = doc(workspace / root / f"authoritative-full-snapshot-bundle-{number}.json", sha)
    decisions = {r["occurrence_id"]: r["disposition"] for r in bundle["decisions"]}
    require(
        len(decisions) == len(bundle["decisions"]) == number
        and set(decisions) == set(bundle["occurrence_ids"])
        and Counter(decisions.values()) == historic["dispositions"] == {"withheld": number}
        and bundle["input_sha256"] == SOURCE_SHA,
        "Wrong authoritative population or dispositions",
    )
    rows = {}
    for r in crosswalk["rows"]:
        if r["wave_size"] != number:
            continue
        require(
            r["classification"] == "unique_exact_row_and_authoritative_wave", "Ambiguous projection"
        )
        (candidate,) = r["release_candidates"]
        oid, ordinal = candidate["occurrence_id"], candidate["row_number"]
        require(oid in decisions and oid not in rows, "Authoritative wave membership differs")
        rows[oid] = (ordinal, r["row_sha256"])
    require(rows.keys() == decisions.keys(), "Missing release linkage")
    if first:
        oid = min(rows, key=lambda i: rows[i][0])
        rows = {oid: rows[oid]}
    return sha, rows


def quote_rows(workspace, coverage, evidence):
    receipt = doc(evidence / "historical-quote-release-full.json", QUOTES)
    historic = coverage["current_scientific_coverage"]
    require(
        receipt["historical_bundle_sha256"] == historic["bundle_sha256"] == BUNDLE_SHA
        and receipt["source_manifest_sha256"] == SOURCE_SHA
        and receipt["member_sha256"] == MEMBER_SHA
        and receipt["census_manifest_sha256"] == CENSUS_SHA,
        "Different quotation release or bundle",
    )
    bundle = doc(workspace / "chemical-scope-full-v3-20261110/bundle.json", BUNDLE_SHA)
    (review,) = bundle["reviews"]
    ids = review["document"]["scope"]["reviewed_target_ids"]
    rows = {
        r["occurrence_id"]: (r["row_number"], r["row_sha256"])
        for r in receipt["exact_release_links"]
    }
    require(
        set(ids) == set(rows) == set(coverage["current_assessed_occurrence_ids"])
        and len(ids) == len(rows) == len(receipt["exact_release_links"]) == 10
        and historic["verified_quotes"] == historic["scientific_assessments"] == 10,
        "Expected ten individually assessed targets",
    )
    return BUNDLE_SHA, rows


def verify_rows(all_rows, census_dir, evidence):
    census = doc(census_dir / "census-manifest.json", CENSUS_SHA)
    scope_dir = evidence / "selected-review-scope-v1"
    scope = doc(scope_dir / "selected-scope-manifest.json", SCOPE)
    require(
        census["source"]["manifest_sha256"] == scope["release_manifest_sha256"] == SOURCE_SHA
        and census["source"]["edge_member_sha256"] == scope["edge_member_sha256"] == MEMBER_SHA
        and census["source"]["edge_member"] == MEMBER,
        "Scope and census differ",
    )
    by_ordinal = {}
    for oid, (ordinal, row_sha) in all_rows.items():
        rebuilt = occurrence_id(
            manifest_sha256=SOURCE_SHA,
            member=MEMBER,
            member_sha256=MEMBER_SHA,
            row_number=ordinal,
            row_sha256=row_sha,
        )
        require(oid == rebuilt and ordinal not in by_ordinal, "Occurrence does not reproduce")
        by_ordinal[ordinal] = (oid, row_sha)
    result = {}
    for part, bits in zip(census["partitions"], scope["partitions"], strict=True):
        first, last = bits["first"], bits["last"]
        require((first, last) == (part["first_row"], part["last_row"]), "Partition mismatch")
        numbers = sorted(n for n in by_ordinal if first <= n <= last)
        if not numbers:
            continue
        bitmap = zlib.decompress(pinned(scope_dir / bits["file"], bits["sha256"]))
        require(digest(bitmap) == bits["bitmap_sha256"], "Different eligibility bits")
        table = pq.read_table(
            pa.BufferReader(pinned(census_dir / part["path"], part["sha256"])),
            columns=["row_number", "occurrence_id", "row_sha256"],
            filters=[("row_number", "in", numbers)],
        )
        require(
            sorted(table["row_number"].to_pylist()) == numbers, "Missing or repeated census ordinal"
        )
        for row in table.to_pylist():
            n = row["row_number"]
            oid, row_sha = by_ordinal[n]
            require(
                (row["occurrence_id"], row["row_sha256"]) == (oid, row_sha),
                "Different census identity",
            )
            offset = n - first
            result[oid] = {
                "ordinal": n,
                "row_sha256": row_sha,
                "eligible": bool(bitmap[offset // 8] & (1 << (offset % 8))),
                "census_partition_sha256": part["sha256"],
                "eligibility_bitmap_sha256": bits["bitmap_sha256"],
            }
    require(result.keys() == all_rows.keys(), "Incomplete verification")
    return result


def run(args):
    workspace, evidence = args.workspace, args.evidence
    attestation = dated_source(args.repo, args.github_record)
    view = doc(workspace / "review-coverage-chemical-scope-v3-20261110.json", VIEW)
    ledger_sha = view["inputs"]["ledger_manifest_sha256"]
    ledger = doc(workspace / LEDGER_NAME, ledger_sha)
    require(
        view["source_manifest_sha256"] == ledger["kg_source_manifest_sha256"] == SOURCE_SHA
        and view["census_manifest_sha256"] == ledger["census_manifest_sha256"] == CENSUS_SHA,
        "Different historical census or release",
    )
    history = doc(evidence / "historical-projections-full-v3.json", PROJECTIONS)
    require(
        history["source_manifest_sha256"] == SOURCE_SHA
        and history["raw_member_sha256"] == MEMBER_SHA,
        "Projection crosswalk from another release",
    )
    first = args.phase == "canary"
    groups = {}
    for size in [116] if first else NAMES:
        groups[str(size)] = wave_rows(size, workspace, view, ledger, history, first)
    if not first:
        groups["quotation"] = quote_rows(workspace, view, evidence)
    all_rows = {}
    owners = defaultdict(list)
    for name, (_, rows) in groups.items():
        for oid, identity in rows.items():
            require(
                all_rows.setdefault(oid, identity) == identity,
                "Overlapping sources disagree on original row",
            )
            owners[oid].append(name)
    verified = verify_rows(
        all_rows, workspace / "validation-20261107/full-native-overlap-expanded", evidence
    )
    counts = {
        name: {
            "canonical_bundle_sha256": sha,
            "verified_occurrences": len(rows),
            "eligible": sum(verified[oid]["eligible"] for oid in rows),
        }
        for name, (sha, rows) in groups.items()
    }
    require(
        all(sum(key != "quotation" for key in names) <= 1 for names in owners.values()),
        "Historical decision waves overlap",
    )
    verified_rows = [
        {"occurrence_id": oid, **row, "historical_groups": owners[oid]}
        for oid, row in sorted(verified.items(), key=lambda p: p[1]["ordinal"])
    ]
    return {
        "phase": args.phase,
        "historical_attestation": attestation,
        "coverage_view_sha256": VIEW,
        "canonical_ledger_sha256": ledger_sha,
        "source_manifest_sha256": SOURCE_SHA,
        "member_sha256": MEMBER_SHA,
        "census_sha256": CENSUS_SHA,
        "december_selected_scope_sha256": SCOPE,
        "groups": counts,
        "release_occurrences": len(all_rows),
        "eligible_occurrences": sum(r["eligible"] for r in verified_rows),
        "overlap": sum(len(v) > 1 for v in owners.values()),
        "eligible_overlap": sum(
            r["eligible"] and len(r["historical_groups"]) > 1 for r in verified_rows
        ),
        "rows": verified_rows,
        "formal_ab_assigned": False,
        "new_scientific_review_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "workspace", "evidence", "github-record", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    payload = encoded(run(args))
    save_once(args.output, payload)
    require(args.output.read_bytes() == payload, "Output readback differs")
    print(digest(payload))
