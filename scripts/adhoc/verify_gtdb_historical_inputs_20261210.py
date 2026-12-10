"""Verify the September GTDB input snapshots, native fingerprint and producer pairs (#776, 2026-12-10).

Inputs are the historical KG checkout, dated execution and merge records, retained source files,
and the checked September membership report. Output is one private pilot or a full comparison.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from bacdive_private_report_20261210 import publish
from check_gtdb_source_membership_20261210 import (
    ASSEMBLY,
    OLD,
    PILOT_ASSEMBLY,
    SEPT,
    SOURCE,
    TAXONOMY,
    checked,
    encoded,
    scan,
    taxonomy_rows,
)

REVISION = "1408e7099d039026d7611c240938d8e177753406"
PINS = {
    "raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
    "raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6",
    "code-before.json": "1e35652ef8b9ebb036582b61e063677571a5eeaddb65fe65920b325732cd34c8",
    "transform.log": "64c3e4c6a49ac1b5244b8e22a5a238adf812e961d03f5eb6c05f98b67ff4bd96",
    "run-receipt.json": "d9425ee4838156fbfcc43e53c446c0ce77fc6e64ef022a98ded6c0f7f6849c13",
}
ADMISSION = "28c76640ac793f69b33c389241bb4f1ecd80dd98c05e2f5de0a85e1b7ba34d77"
MERGE = "1d67f1061b9edb4cfca88c78e97402e36776e9ab46ec22240e90bf9d0e6bffc5"
MEMBERSHIP = {
    False: "830cb5ebc3b9cf97b700256875717d0eb86b99384a694bfbc9c932e6edf3dff9",
    True: "fe3f0a7a65e91b72d6a703b64eb5359f6ad0056ca0bcb298ee2e41c49c1a6333",
}
FINGERPRINT_SOURCE = "kg_microbe/utils/transform_fingerprint.py"
PRODUCER_SOURCE = "kg_microbe/transform_utils/gtdb/gtdb.py"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fingerprint_evidence(historical, current, raw_dir, declaration, marker):
    # Import the historical implementation from the pinned checkout in the KG runtime.
    sys.path.insert(0, str(historical))
    from kg_microbe.utils import transform_fingerprint as native

    require(
        Path(native.__file__).resolve() == historical / FINGERPRINT_SOURCE,
        "Fingerprint module outside the enrolled historical checkout",
    )
    require(declaration == ["data/raw/taxdump.tar.gz"], "Different source declaration")
    previous = native.data_fingerprint(historical, declaration, raw_dir)
    require(
        previous == marker["data"], "Historical declarations did not reproduce the producer marker"
    )
    current_digest = native.data_fingerprint(current, declaration, raw_dir)
    changed = [
        name
        for name in native.SHARED_DATA_INPUTS
        if (historical / name).read_bytes() != (current / name).read_bytes()
    ]
    return {
        "algorithm_sha256": hashlib.sha256(
            (historical / FINGERPRINT_SOURCE).read_bytes()
        ).hexdigest(),
        "declared_by_producer": declaration,
        "shared_inputs": sorted(native.SHARED_DATA_INPUTS),
        "historical_data_sha256": previous,
        "current_checkout_data_sha256": current_digest,
        "changed_shared_input_paths": sorted(changed),
    }


def source_evidence(opts):
    attempt = opts.rebuild / "attempt-5cenu5jq"
    merge_dir = opts.rebuild / "merge-attempt-9faxocfp"
    blobs = {name: checked(attempt / name, pin) for name, pin in PINS.items()}
    before, after = (
        json.loads(blobs[name])["scientific"] for name in ("raw-before.json", "raw-after.json")
    )
    code = json.loads(blobs["code-before.json"])
    execution = json.loads(blobs["run-receipt.json"])
    admission = json.loads(checked(merge_dir / "source-admission.json", ADMISSION))
    merged = json.loads(checked(merge_dir / "run-receipt.json", MERGE))
    manifest = json.loads(checked(opts.release_manifest, SEPT))
    archive = opts.release_manifest.with_name("merged-kg.tar.gz")
    archive_entry = merged["outputs"][str(opts.rebuild / "merged" / archive.name)]
    with archive.open("rb") as stream:
        archive_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    require(
        archive_sha == archive_entry["sha256"] and archive.stat().st_size == archive_entry["bytes"],
        "September archive differs from the completed merge",
    )
    require(
        merged["source_admission_envelope"]["sha256"] == ADMISSION
        and merged["transform_execution_receipt"]["sha256"]
        == admission["transform_execution_receipt"]["sha256"]
        == PINS["run-receipt.json"],
        "Different historical execution lineage",
    )
    require(
        admission["expected_commit"] == execution["expected_head"] == REVISION,
        "Different historical source revision",
    )
    (command,) = (
        entry for entry in execution["commands"] if entry["argv"][1:4] == ["run", "kg", "transform"]
    )
    require(
        command["exit_code"] == 0
        and command["log"]["sha256"] == PINS["transform.log"]
        and ["-s", "gtdb"] in [command["argv"][n : n + 2] for n in range(len(command["argv"]))],
        "Different transform command or log",
    )
    (diagnostic,) = (
        entry for entry in execution["commands"] if entry["log"]["path"].endswith("/freshness.json")
    )
    freshness = json.loads(checked(attempt / "freshness.json", diagnostic["log"]["sha256"]))
    (gtdb_status,) = (row["status"] for row in freshness["sources"] if row["source"] == "gtdb")
    for path in (FINGERPRINT_SOURCE, PRODUCER_SOURCE, "kg_microbe/transform_utils/constants.py"):
        checked(opts.historical / path, code[path]["sha256"])
    module = execution["runtime_before"]["runtime"]["modules"][
        "kg_microbe.transform_utils.gtdb.gtdb"
    ]
    require(
        execution["runtime_before"] == execution["runtime_after"]
        and module["sha256"] == code[PRODUCER_SOURCE]["sha256"],
        "Historical GTDB runtime differs",
    )

    recs = execution["actual_producer_receipts"]["gtdb"]

    def receipt(name):
        return json.loads(checked(attempt / "source-receipts/gtdb" / name, recs[name]["sha256"]))

    marker, final = receipt("source_fingerprint.json"), receipt("source_finalization.json")
    raw_dir = opts.kg / "data/raw"
    require(
        Path(final["raw_input_directory"]) == raw_dir and Path(command["cwd"]) == opts.kg,
        "Different recorded GTDB directories",
    )
    snapshots = {}
    for name, pin in TAXONOMY.items():
        rel = "gtdb/" + name
        path = raw_dir / rel
        witness = {"resolved": str(path), "bytes": path.stat().st_size, "sha256": pin}
        require(before[rel] == after[rel] == witness, "Protected native taxonomy snapshots differ")
        snapshots[rel] = witness
    fp = fingerprint_evidence(
        opts.historical, opts.kg, raw_dir, final["declared_data_inputs"], marker
    )
    require(
        "data=" + marker["data"][:20]
        in manifest["provenance"]["configured_source_markers"]["gtdb"],
        "Release does not name the retained GTDB data marker",
    )
    wanted = [
        "[transform] gtdb: starting",
        "Input directory: data/raw/gtdb",
        "  Found 878998 bacterial genomes",
        "  Found 22343 archaeal genomes",
        "[transform] gtdb: done — nodes.tsv: 1,148,712 rows; edges.tsv: 1,471,034 rows",
    ]
    lines = blobs["transform.log"].decode("utf-8", errors="replace").splitlines()
    locations = [lines.index(text) + 1 for text in wanted]
    require(
        locations == sorted(locations) and all(lines.count(text) == 1 for text in wanted),
        "GTDB source log evidence differs",
    )

    producer = opts.kg / "data/transformed/gtdb"
    for name, identity in final["members"].items():
        require(
            admission["admission_before"]["identities"][str(producer / name)]
            == admission["admission_after"]["identities"][str(producer / name)]
            == identity,
            "Changed GTDB member at merge admission",
        )
    return {
        "historical_revision": REVISION,
        "execution_inputs_sha256": PINS,
        "merge_receipt_sha256": MERGE,
        "source_admission_sha256": ADMISSION,
        "producer_receipts": {name: x["sha256"] for name, x in recs.items()},
        "output_members": final["members"],
        "protected_taxonomy": snapshots,
        "fingerprint": fp,
        "producer_code_sha256": module["sha256"],
        "transform_log_lines": locations,
        "whole_freshness_command_exit": diagnostic["exit_code"],
        "gtdb_freshness_status": gtdb_status,
        "freshness_report_sha256": diagnostic["log"]["sha256"],
        "release_archive_sha256": archive_sha,
        "release_manifest_sha256": SEPT,
    }


def compare_edges(stream, native, membership, full):
    """Verify the physical producer relation against the same unique source set as the release."""
    seen = set()
    pilot = {}

    def visit(ordinal, line, pair, direction, pred, relation, source):
        if direction != "forward" or (pred, relation) != OLD or source != SOURCE:
            return
        acc = pair[0].removeprefix(ASSEMBLY)
        if not full and acc != PILOT_ASSEMBLY:
            return
        if acc not in native or acc in seen or native[acc][0] != pair[1]:
            raise ValueError("Missing, conflicting, or repeated native producer assignment")
        seen.add(acc)
        if acc == PILOT_ASSEMBLY:
            pilot.update(
                producer_data_row=ordinal,
                producer_row_sha256=hashlib.sha256(line).hexdigest(),
                accession=acc.decode(),
                species=pair[1].decode(),
            )

    physical = scan(stream, visit)
    previous = membership["pilot"]
    require(
        pilot.get("accession") == previous["accession"]
        and pilot.get("species") == previous["released_species"],
        "Different retained release control",
    )
    require(
        seen == set(native)
        and len(seen) == membership["eligible_occurrences_checked"] == membership["same_species"]
        and not membership["exceptions"]
        and not membership["source_accessions_without_an_eligible_edge"],
        "Producer or release population differs",
    )
    return physical, {
        "selected_distinct_pairs": len(seen),
        "physical_pilot": pilot,
        "release_pilot": previous,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("historical", "kg", "rebuild", "release-manifest", "membership", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    opts = parser.parse_args()
    full = opts.verified_pilot is not None
    evidence = source_evidence(opts)
    membership = json.loads(checked(opts.membership, MEMBERSHIP[full]))
    native = taxonomy_rows(opts.kg / "data/raw/gtdb", None if full else PILOT_ASSEMBLY)
    with (opts.kg / "data/transformed/gtdb/edges.tsv").open("rb") as stream:
        physical, comparison = compare_edges(stream, native, membership, full)
    require(
        {k: physical[k] for k in ("bytes", "sha256")} == evidence["output_members"]["edges.tsv"],
        "Different physical GTDB producer table",
    )
    report = {
        **evidence,
        **comparison,
        "producer_edge_member": physical,
        "membership_sha256": MEMBERSHIP[full],
        "individual_assessments_added": 0,
        "production_credit_added": 0,
    }
    if full:
        pilot = encoded(
            {**report, "selected_distinct_pairs": 1, "membership_sha256": MEMBERSHIP[False]}
        )
        checked(opts.verified_pilot, hashlib.sha256(pilot).hexdigest())
        report["verified_pilot_sha256"] = hashlib.sha256(pilot).hexdigest()
    publish(opts.out, encoded(report))
    print(hashlib.sha256(encoded(report)).hexdigest(), len(native))


if __name__ == "__main__":
    main()
