"""Verify original assessment files in place and publish a metadata-only local delta.

The original operator's campaign is read-only. The output directory belongs to a
separate private operator checkout. This command neither runs an assessor nor
extends a predecessor ledger. EdgeMech nonblind coverage, 2026-12-10.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import datetime
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from kg_microbe_curation.identity import occurrence_id
from verified_native_table_20261210 import checked_value
from verified_native_task50_20261210 import verify as verify_task50

FORMAT = "edgemech-native-local-delta/v1"
PILOT = 5924097
PILOT_MANIFEST = "94d9a850c15fce108f37a1c0a0ea2c87700b84d00ca064e36c7ebf2c624b6e9e"
PILOT_FINAL = "f1d16362983169fac20e591bb4633cb70e18cbf8de8b631883ab27db58b95db2"
P = Path("science-checkout/.temp/bacdive-field-shape-wave-20261209-216-01/preparation-owner/accession-refill-preparation-19")
F = Path("science-source-ordering-checkout/scripts/adhoc/.temp/native-bacdive-field-shape-wave-20261209-216-01")
PREPARATION = Path("science-source-ordering-checkout/scripts/adhoc/.temp/native-neutral-source-read-preparation-20261209-197-01")
HASH_KEYS = {"row_sha256", "assessment_sha256", "native_final_sha256", "independent_final_sha256"}
ENUMS = {
    "artifact_status": {"PASS", "HOLD"},
    "process_status": {"PASS", "LIMITED", "HOLD", "UNKNOWN"},
    "source_status": {"PASS", "LIMITED", "HOLD", "UNKNOWN"},
    "outer_status": {"EXIT_0", "PENDING", "UNKNOWN"},
    "source_extent": {"FULL_ARTICLE", "TARGETED_PAGES", "ABSTRACT", "METADATA", "UNKNOWN"},
    "scope_level": {"INDIVIDUAL", "TYPE_DESIGNATION", "GROUP_WITH_MEMBERSHIP", "UNRESOLVED"},
}


def read_native(root, relative):
    path = root / relative
    core.require(not relative.is_absolute() and ".." not in relative.parts and path.resolve(strict=True) == path,
                 "Native path must be beneath its original root without links")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as handle:
        before = os.fstat(handle.fileno())
        core.require(stat.S_ISREG(before.st_mode), "Expected a regular native source")
        data = handle.read()
        after = path.lstat()
        core.require((before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns, before.st_size) ==
                     (after.st_dev, after.st_ino, after.st_mode, after.st_mtime_ns, len(data)) and
                     after.st_size == len(data), "Native file changed during readback")
    return data


def pilot(root):
    n = PILOT
    case = P / f"case-{n}"
    paths = [case / "control" / name for name in (f"TASK-{n}-01.md", f"REGISTRATION-{n}-01.json", "INPUTS.sha256")]
    paths += [case / "reviewer-input" / name for name in (
        "RELEASE-ROW.tsv", "EDGE-HEADER.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv", "NODE-HEADER.tsv")]
    paths += [case / f"reviewer-output-{n}-01" / name for name in (
        "ASSESSMENT.json", "ACCEPTANCE.json", "COMPLETION.json", "EVIDENCE-PINS.sha256", "REPORT.md",
        "ISSUANCE.md", "READBACK.json", "NATIVE-FINAL.md", "cli.stderr", "events.jsonl")]
    paths += [F / f"INDEPENDENT-TASK50-{n}-{name}-01.md" for name in ("ACTUAL-STARTUP", "FINAL", "INPUT-CALLER-REVIEW")]
    paths += [PREPARATION / "task50-m1575-assessment-caller-01" / f"INVOKE-ASSESSMENT-{n}-01.sh"]
    data = {p.name: read_native(root, p) for p in paths}
    refs = {p.name: {"path": p.as_posix(), "sha256": core.sha(data[p.name])} for p in paths}
    manifest = "".join(f"{r['sha256']}  {r['path']}\n" for r in refs.values()).encode()
    checked_value(core.sha(manifest), PILOT_MANIFEST, "22-file pilot manifest")
    row = json.loads(data["ASSESSMENT.json"])
    scope = {}
    digest, axes = verify_task50(data, refs, row, row, scope)
    observed = scope["independent_disposition"]
    final = observed["independent_final"]["sha256"]
    checked_value(final, PILOT_FINAL, "reviewed pilot source extent")
    checked_value(observed["observer_outer"]["exit_code"], 0, "coordinator-attributed caller exit")
    return {"ordinal": n, "occurrence_id": row["occurrence_id"], "row_sha256": digest, "categories": axes,
            "assessment_sha256": refs["ASSESSMENT.json"]["sha256"], "native_final_sha256": refs["NATIVE-FINAL.md"]["sha256"],
            "independent_final_sha256": final, "native_task_complete_utc": observed["native_task_complete_utc"],
            "artifact_status": "PASS", "process_status": "LIMITED", "source_status": "PASS", "outer_status": "EXIT_0",
            "source_extent": "TARGETED_PAGES", "scope_level": "GROUP_WITH_MEMBERSHIP", "verified_file_count": len(paths)}


def checked_projection(value, original):
    fields = HASH_KEYS | ENUMS.keys() | {"ordinal", "occurrence_id", "categories", "native_task_complete_utc", "verified_file_count"}
    checked_value(set(value), set(fields), "permitted metadata fields")
    checked_value(value["ordinal"], original, "requested original")
    core.require(type(original) is int and original > 0, "Invalid ordinal")
    for k in HASH_KEYS:
        core.require(type(value[k]) is str and re.fullmatch("[a-f0-9]{64}", value[k]), "Invalid digest")
    identifier = occurrence_id(manifest_sha256=core.MANIFEST, member=core.MEMBER, member_sha256=core.MEMBER_SHA,
                               row_number=original, row_sha256=value["row_sha256"])
    checked_value(value["occurrence_id"], identifier, "September occurrence")
    for k, permitted in ENUMS.items():
        core.require(type(value[k]) is str and value[k] in permitted, "Unexpected scope category")
    checked_value(value["artifact_status"], "PASS", "accepted individual assessment")
    checked_value(set(value["categories"]), set(core.CATEGORIES), "six original axes")
    for k, choice in value["categories"].items():
        core.require(type(choice) is str and choice in core.CATEGORIES[k], "Unrecognized axis category")
    stamp = value["native_task_complete_utc"]
    core.require(type(stamp) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", stamp),
                 "Unrecognized terminal clock")
    datetime.fromisoformat(stamp)
    core.require(type(value["verified_file_count"]) is int and value["verified_file_count"] > 0, "Missing verified sources")
    return value


def publish(root, output, value):
    directory = output.parent.resolve(strict=True)
    core.require(directory == output.parent and not directory.is_relative_to(root) and
                 directory.stat().st_uid == os.getuid() and stat.S_IMODE(directory.stat().st_mode) == 0o700,
                 "Output must be in a separate private operator directory")
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".native-local-") as private:
        private.write(payload)
        private.flush()
        os.fsync(private.fileno())
        identity = os.fstat(private.fileno())
        os.link(private.name, output)
        core.private_readback(output, payload)
        published = output.lstat()
        checked_value((published.st_dev, published.st_ino, published.st_mode), (identity.st_dev, identity.st_ino, identity.st_mode),
                      "exclusively installed private inode")
    return hashlib.sha256(payload).hexdigest()


def verify_enrolled(root, ordinals):
    import verified_native_task51_20261210 as first
    import verified_native_task51_last_20261210 as last
    import verified_native_task51_remaining_20261210 as remaining
    import verified_native_task52_20261210 as task52
    import verified_native_task54_20261210 as task54

    enrollments = ((first.FINAL_PINS, first.verify_native_local), (remaining.FINAL_PINS, remaining.verify_native_local),
                   ((last.ORIGINAL,), last.verify_native_local), (task52.FINAL_PINS, task52.verify_native_local),
                   (task54.PROFILES, task54.verify_native_local))
    readers = {ordinal: reader for originals, reader in enrollments for ordinal in originals}
    checked_value(len(readers), sum(len(originals) for originals, _ in enrollments), "distinct enrolled profiles")
    core.require(PILOT not in readers and ordinals and len(ordinals) == len(set(ordinals)) and set(ordinals) <= {PILOT, *readers},
                 "Unknown or duplicate original in this delta")
    records = []
    for number in ordinals:
        case = pilot(root) if number == PILOT else readers[number](root, number)
        records.append(checked_projection(case, number))
    checked_value(len({r["occurrence_id"] for r in records}), len(records), "unique local occurrence IDs")
    return records


def diagnostic(error):
    # The operator can locate a failed check in the reviewed public code without
    # receiving any exception text, filesystem paths or private values.
    allowed = {"verified_native_task50_20261210.py", "verified_native_task51_20261210.py",
               "verified_native_task51_last_20261210.py", "verified_native_task51_remaining_20261210.py",
               "verified_native_task52_20261210.py", "verified_native_task54_20261210.py", "verified_native_local_profile_20261210.py",
               "verify_native_local_assessment_delta_20261210.py"}
    stage = "input"
    frame = error.__traceback__
    while frame is not None:
        name = Path(frame.tb_frame.f_code.co_filename).name
        if name in allowed:
            stage = name.removesuffix(".py") + "-" + str(frame.tb_lineno)
        frame = frame.tb_next
    return stage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-root", type=Path, required=True)
    parser.add_argument("--ordinal", required=True, type=int, action="append")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        root = args.campaign_root.resolve(strict=True)
        records = verify_enrolled(root, args.ordinal)
        result = {"format": FORMAT, "originals": records, "accepted_in_this_delta": len(records),
                  "cumulative_predecessor_verified": False, "new_formal_credit": 0, "new_calibration_credit": 0,
                  "new_production_credit": 0}
        digest = publish(root, args.out.absolute(), result)
    except Exception as error:
        parser.exit(1, "Native-local verification failed at " + diagnostic(error) + ".\n")
    print(json.dumps({"format": FORMAT, "verified_originals": len(records), "receipt_sha256": digest}, sort_keys=True))


if __name__ == "__main__":
    main()
