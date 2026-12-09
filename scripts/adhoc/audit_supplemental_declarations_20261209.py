"""Issue 224, 2026-12-09. Cross-check seven private M5 supplemental declaration receipts.

Inputs are frozen Git sources, the seven receipts and union, a release readback of
historical pilot identities, and the selected-scope index. The default report
contains aggregate counts. Use --private-details to save an identifier-only
readback for a private archive.
"""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import zlib
from datetime import datetime
from pathlib import Path

ARCHIVE = "d8ae6a6d14e26791544e6a3a15dd4d72d5cacab2"
REVISION_COMMIT = "10e95c99f5b3cd2279e4abe458dd7b14ea6433ea"
UNION = "877dae17cc919f47268f0ef3484d264364ff1cd2100388074ed42134cba81b50"
PILOT = "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"
CANDIDATES = "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
CUTOFF = "2026-11-20T05:26:45+00:00"
PINS = [
    "c09d106a3d96a204ac63e609d836d3a1f62abcaef0feb2070d18b843b91d7e31",
    "30b8f927fc4778563cb7acd934109b03e880f332c071f7ff88c0dd965125d015",
    "53b0638adfe799cd4ad4bdfeeccd3241baf93851ba89d1a451354e99dc16b749",
    "771977906fef222269a78f62522fe15ba681d3ad3131ae19ed9e940bbc65efd7",
    "ea17bf6873998500e6f8c0fe18705157773e5868ac7a2e623858a116724e3ae7",
    "e754f6750518b945ad17473c00c198434314479c3c3167cabc68bfe0003c89cc",
    "757643f4cd81b3a2c859a00ffa49c6677989e6a5aff063bc3a85a981d5eb507a",
]
ID_FIELDS = [
    "new_declared_assessed_occurrence_ids",
    "additional_declared_decision_and_assessment_occurrence_ids",
    "additional_declared_decision_occurrence_ids",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(data, expected):
    require(hashlib.sha256(data).hexdigest() == expected, f"Unexpected bytes for {expected}")
    return data


def git_blob(repo, commit, path):
    return subprocess.check_output(["git", "-C", str(repo), "show", f"{commit}:{path}"])


def pinned(path, digest):
    return json.loads(verify(path.read_bytes(), digest))


def eligible(scope_dir, manifest, ordinal):
    parts = [p for p in manifest["partitions"] if p["first"] <= ordinal <= p["last"]]
    require(len(parts) == 1, "Missing or overlapping ordinal ranges")
    part = parts[0]
    packed = verify((scope_dir / part["file"]).read_bytes(), part["sha256"])
    raw = verify(zlib.decompress(packed), part["bitmap_sha256"])
    offset = ordinal - part["first"]
    return bool(raw[offset // 8] & (1 << (offset % 8)))


def fixture_producers(repo, docs):
    one, two, three, four, five, six = docs[:6]
    # Two input bindings give content digests but omit producer filenames.
    # Resolve the corresponding immutable blobs within the original tree.
    tree = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "-rz", ARCHIVE])
    paths = {}
    for record in tree.split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            paths[metadata.split()[-1].decode()] = os.fsdecode(path)
    return {
        one["producer_source"]: one["producer_source_sha256"],
        two["producer_source"]: two["producer_source_sha256"],
        **three["observations"]["source_factory_pins"],
        four["producer_source"]: four["producer_sha256"],
        five["producer_test"]: five["producer_test_sha256"],
        five["producer_helper"]: five["producer_helper_sha256"],
        paths["8da98fdc6023d6d73ba2c6536e577b4786498d56"]: six["bindings"][0][
            "producer_test_sha256"
        ],
        paths["fab22a90682dfd6b77e6bb5a21c280c805d1530d"]: six["bindings"][0][
            "followup_test_sha256"
        ],
        six["bindings"][1]["producer_test"]: six["bindings"][1]["producer_test_sha256"],
    }


def audit(args):
    docs = [
        pinned(args.private / f"ADDITIONAL-DECLARED-CANDIDATES-{n:02}.json", pin)
        for n, pin in enumerate(PINS, 1)
    ]
    union = pinned(args.private / "additional-records01-07-union.json", UNION)["IDs"]
    groups = [next(doc[k] for k in ID_FIELDS if k in doc) for doc in docs]
    require(
        sorted(oid for group in groups for oid in group) == union and len(set(union)) == 11,
        "Declaration union does not match",
    )
    pilot = pinned(args.release_readback, PILOT)
    ledger = pinned(args.candidates, CANDIDATES)["candidate_union_ids"]
    require(
        len(ledger) == len(set(ledger)) == 1287 and not set(union).intersection(ledger),
        "Ledger mismatch",
    )
    scope = pinned(args.scope / "selected-scope-manifest.json", SCOPE)
    require(
        pilot["source_manifest_sha256"] == scope["release_manifest_sha256"]
        and pilot["member_sha256"] == scope["edge_member_sha256"],
        "Population mismatched",
    )
    last = docs[6]
    revision_file = last["source_repository_relative_name"]
    declared = json.loads(
        verify(git_blob(args.repo, REVISION_COMMIT, revision_file), last["source_sha256"])
    )["revisions"]
    time = subprocess.check_output(
        ["git", "-C", str(args.repo), "show", "-s", "--format=%cI", REVISION_COMMIT], text=True
    ).strip()
    require(
        datetime.fromisoformat(time) < datetime.fromisoformat(CUTOFF),
        "Revision commit after cutoff",
    )
    rows = {r["occurrence_id"]: r for r in declared}
    pilot_rows = {r["occurrence_id"]: r for r in pilot["exact_release_links"]}
    require(
        len(rows) == 3
        and len(pilot_rows) == 10
        and set(rows) == set(groups[6]) == set(union) & set(pilot_rows),
        "Pilot overlap differs from three revisions",
    )
    selected = sorted(rows)[:1] if args.phase == "canary" else sorted(rows)
    links = []
    for oid in selected:
        r = rows[oid]
        require(
            all(r[k] == pilot_rows[oid][k] for k in ["row_number", "row_sha256", "occurrence_id"]),
            "Revision row identity differs",
        )
        links.append(
            dict(
                occurrence_id=oid,
                row_number=r["row_number"],
                row_sha256=r["row_sha256"],
                selected_scope_eligible=eligible(args.scope, scope, r["row_number"]),
            )
        )
    fixtures = []
    producers = {}
    if args.phase == "full":
        producers = fixture_producers(args.repo, docs)
        for source, expected in producers.items():
            verify(git_blob(args.repo, ARCHIVE, source), expected)
        require(
            docs[0]["fixture_content_and_producer_inspected"]
            and not docs[1]["native_fixture_scientific_review_declared"]
            and docs[1]["source_content_and_saved11_database_variants_inspected"]
            and all("fixture" in r for r in docs[2]["observations"]["distinct_review_ids"])
            and "Synthetic" in docs[2]["observations"]["explicit_content_context"]
            and "fixture explicitly writes" in docs[3]["producer_observation"]
            and "mocked" in docs[4]["producer_content_binding"]
            and docs[5]["bindings"][0]["retained_source_manifest_synthetic"]
            and "mocked" in docs[5]["bindings"][1]["binding_scope"],
            "Fixture evidence mismatch",
        )
        for n, group in enumerate(groups[:6], 1):
            fixtures.extend(dict(occurrence_id=oid, source_receipt=n) for oid in group)
    return {
        "phase": args.phase,
        "scope": "Historical supplemental declarations in seven saved M5 receipts only",
        "proposed_cutoff": CUTOFF,
        "source_git_commit": REVISION_COMMIT,
        "source_committer_time": time,
        "archive_git_commit": ARCHIVE,
        "revision_source_sha256": last["source_sha256"],
        "union_sha256": UNION,
        "supplemental_receipt_sha256": PINS,
        "release_readback_sha256": PILOT,
        "candidate_ledger_sha256": CANDIDATES,
        "selected_scope_manifest_sha256": SCOPE,
        "exact_pilot_revisions_verified": links,
        "fixture_declarations": fixtures,
        "fixture_producer_digests_verified": producers,
        "archive_complete": False,
        "queue_A_count": None,
        "queue_B_count": None,
        "new_scientific_review_credit": 0,
    }


def aggregate(result):
    revisions = result["exact_pilot_revisions_verified"]
    fixtures = result["fixture_declarations"]
    return {
        "format": "edgemech-historical-supplement-aggregate/v1",
        "phase": result["phase"],
        "proposed_cutoff": result["proposed_cutoff"],
        "declaration_receipts_in_pinned_union": len(result["supplemental_receipt_sha256"]),
        "declaration_union_sha256": result["union_sha256"],
        "original_revision_source_sha256": result["revision_source_sha256"],
        "release_pilot_readback_sha256": result["release_readback_sha256"],
        "selected_scope_manifest_sha256": result["selected_scope_manifest_sha256"],
        "declarations_dispositioned": len(fixtures) + len(revisions),
        "fixture_declarations": len(fixtures),
        "fixture_producer_sources_verified": len(result["fixture_producer_digests_verified"]),
        "previously_counted_pilot_revisions": len(revisions),
        "selected_scope_eligible_pilot_revisions": sum(
            row["selected_scope_eligible"] for row in revisions
        ),
        "additional_eligible_prior_assessment_occurrences_from_dispositioned_declarations": 0,
        "archive_complete": result["archive_complete"],
        "queue_A_count": result["queue_A_count"],
        "queue_B_count": result["queue_B_count"],
        "new_scientific_review_credit": result["new_scientific_review_credit"],
    }


def publish(output, result):
    # Verify complete bytes before exposing the destination. link() refuses
    # an existing output, including a destination created by a concurrent run.
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as stream:
        staging = Path(stream.name)
    try:
        staging.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        require(json.loads(staging.read_bytes()) == result, "Staged result differs")
        os.link(staging, output)
        require(json.loads(output.read_bytes()) == result, "Persisted result differs")
    finally:
        staging.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["private", "repo", "release-readback", "candidates", "scope", "output"]:
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=["canary", "full"])
    parser.add_argument(
        "--private-details",
        action="store_true",
        help="include individual identifiers and producer paths in a private receipt",
    )
    args = parser.parse_args()
    result = audit(args)
    publish(args.output, result if args.private_details else aggregate(result))


if __name__ == "__main__":
    main()
