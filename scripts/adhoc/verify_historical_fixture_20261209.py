"""Resolve one archived timing-unknown record and the #331 deferral for #224, 2026-12-09.

Inputs: pinned retained audit files, the historical Git checkout and the #331
receipt. Replay one historical pytest fixture and publish aggregate evidence only.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_supplemental_declarations_20261209 import CUTOFF, git_blob, pinned, require, verify
from prepare_bacdive_citation_20261208 import encoded, save_once

DISCOVERY = "d8ae6a6d14e26791544e6a3a15dd4d72d5cacab2"
AUDIT = "scripts/adhoc/provenance/restart-discovery-accounting-20261126/all-json-summary.json"
AUDIT_SHA = "9dcab54fda7d1e814a978d76137d36e3a35d243f809bbbcc0f7277f3de96b312"
HISTORICAL = "d75359fb80020d6e634932ddd4e6f4d32f387822"
TEST = "tests/test_m5_round02_archived_adjudicator.py"
TEST_NAME = "test_archived_inspection_keeps_missing_matrix_citation_and_missing_pair"
SOURCE = {
    TEST: "6bb4575fdd90ab4c606f193d19e876f530166a37e9bb243bb3d992c4c06eca13",
    "scripts/adhoc/canary_m5_round02_archived_adjudicator_20261116.py":
        "e8e6be8222aaee593bd9b96cafb7cf99b34c2b91c60987cf6c56b8190866b6fd",
    "scripts/adhoc/archive_m5_round02_adjudicator_replay_20261116.py.txt":
        "09ccaf067b0a45155362f14aa48c86fa4d62384d4718a92e046b3ef3a15c3e53",
}
LEGACY = "6f6d020dc72c63f799cd0cf4e0d77447d45236428bbae3f0e30defc3bc9ea01b"
TIMING = "unknown_or_incomplete_declared_timing"


def archived_fixture(checkout, expected):
    with TemporaryDirectory() as temporary:
        root = Path(temporary) / "pytest"
        source = Path(temporary) / "source"
        source.mkdir()
        archive = Path(temporary) / "producer.tar"
        # The 1.1 MiB source subset comes from immutable Git objects. No files in
        # the caller's working tree participate in the historical test execution.
        subprocess.run(["git", "-C", checkout, "archive", "-o", archive, HISTORICAL, "--",
                        TEST, "pyproject.toml", "scripts/adhoc", "src/edgemech", "conf"], check=True)
        subprocess.run(["tar", "-xf", archive, "-C", source], check=True)
        for path, sha in SOURCE.items():
            verify(git_blob(checkout, DISCOVERY, path), sha)
            verify((source / path).read_bytes(), sha)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(source / "src"),
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="", PYTEST_PLUGINS="")
        subprocess.run([sys.executable, "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider",
                        "--basetemp", root, f"{TEST}::{TEST_NAME}"], cwd=source, env=env, check=True)
        [produced] = [p for p in root.glob("*/input.json") if not p.parent.is_symlink()]
        for name, content in expected.items():
            require((produced.parent / name).read_bytes() == content, f"Historical fixture differs for {name}")


def audit(checkout, saved, legacy):
    public = json.loads(verify(git_blob(checkout, DISCOVERY, AUDIT), AUDIT_SHA))
    summary = pinned(saved / "summary.json", public["audit_summary_sha256"])
    require(public["audit_documents_sha256"] == summary["documents_sha256"], "Structural audit pins differ")
    docs = pinned(saved / "documents.json", summary["documents_sha256"])
    locations = pinned(saved / "locators.json", summary["locators_sha256"])
    require(len(docs) == public["structural_audit_source_variants"] == summary["byte_variant_count"] and
            len(locations) == summary["locator_count"], "Structural inventory counts differ")
    times = Counter(d["timing"] for d in docs)
    require(times == summary["variant_timing_counts"] and times[TIMING] == 1, "Timing classification differs")
    [doc] = [d for d in docs if d["timing"] == TIMING]
    [locator] = [record for record in locations if record["sha256"] == doc["sha256"]]
    require(locator["status"] == "parsed_observations_only" and Path(locator["path"]).name == "input.json",
            "Missing original fixture locator")
    original = verify((saved / "input.json").read_bytes(), doc["sha256"])
    record = json.loads(original)
    [source] = record["source"]["inputs"]
    require(source["path"] == "packet.json" and len(original) == locator["bytes"], "Wrong input binding")
    packet = verify((saved / "packet.json").read_bytes(), source["sha256"])
    require(record["targets"] == [{"path": "packet.json", "selector": "occurrence_id=original", "target_id": "original"}]
            and json.loads(packet)["occurrence_id"] == "original" and not doc["declared_assessed_occurrence_ids"]
            and not doc["orphan_assessment_occurrence_ids"] and not doc["declared_occurrence_targets_without_assessments"]
            and doc["started_at_declared"] is None and doc["finished_at_declared"] is None, "Fixture scope differs")
    archived_fixture(checkout, {"input.json": original, "packet.json": packet})
    prior = pinned(legacy, LEGACY)
    require(prior["ordinal"] == 1 and prior["eligible"] is False and prior["proposed_cutoff"] == CUTOFF
            and prior["storage_decision"] == "deferred/withheld/not_assessed"
            and prior["decision_attribution"] == "automatically constructed offline accounting canary"
            and prior["source_states"] == {"deferred": 1, "unprocessed": 999}
            and prior["incremental_prior_assessment_occurrences"] == prior["scientific_review_credit"] == 0,
            "Legacy disposition differs from #331")
    return {"format": "edgemech-historical-source-classes/v1", "audit_commit": DISCOVERY,
            "audit_summary_sha256": AUDIT_SHA, "structural_variants": len(docs), "declared_timing_counts": dict(times),
            "unknown_timing_fixture_variants": 1, "historical_producer_commit": HISTORICAL,
            "historical_test_sha256": SOURCE[TEST], "reproduced_input_and_packet_files": 2,
            "declared_eligible_occurrences_from_fixture": 0, "legacy_receipt_sha256": LEGACY,
            "legacy_states": prior["source_states"], "legacy_excluded_automatic_deferrals": 1,
            "additional_eligible_assessed_occurrences": 0, "new_scientific_review_credit": 0,
            "proposed_cutoff": CUTOFF, "archive_complete": False, "queue_A_count": None, "queue_B_count": None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("checkout", "saved", "legacy", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    output = encoded(audit(args.checkout.resolve(), args.saved, args.legacy))
    save_once(args.out, output)
    require(args.out.read_bytes() == output, "Saved aggregate differs")
    print(hashlib.sha256(output).hexdigest())
