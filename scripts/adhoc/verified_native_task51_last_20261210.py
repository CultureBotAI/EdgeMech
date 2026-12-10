"""Validate the final enrolled Task 51 native profile in place; return categorical metadata.

The operator's signed scope and reviewed source pins are registered for the single
original. No article text, private prompts or event content leave the host, 2026-12-10.
"""

import json
import re

import nonblind_six_axis_coverage_20261209 as core
from task18_deposit_assessments_20261210 import members
from task19_deposit_assessments_20261210 import check_zero, verify_evidence_pins
from verified_native_certificate_20261210 import check_terminal, verify_pins
from verified_native_comparison_review_20261210 import read_fields
from verified_native_paired_json_20261210 import issued_with_scaffold
from verified_native_table_20261210 import checked_value
from verified_native_task47_markdown_20261210 import check_source_axes
from verified_native_task51_remaining_20261210 import INDEX, INDEX_PIN, source_paths
from verify_native_local_assessment_delta_20261210 import checked_projection, read_native

ORIGINAL = 5924517
FINAL_PIN = "4b65e0eb840e42bfb6af8467ae7accbc696fdac755f4ed33c40054eada703d15"
ENROLLED = {
    "ASSESSMENT.json": "a8ab9824862e73ecd597d8315dbd3f1c5c08ca403fdab538b78a4ca168263c57",
    "NATIVE-FINAL.md": "6ff1ecd8040e675c905ead17f040fa8b3d6f1aeabe54d1b9c88f0a99f91a96d2",
    f"INDEPENDENT-TASK51-{ORIGINAL}-INPUT-CALLER-REVIEW-01.md":
        "4a7e898095ba9f4c4c25fcc16cf4b176f2cc09f06ed60a868f1dc4d312b2c388",
    f"INDEPENDENT-TASK51-{ORIGINAL}-FINAL-01.md": FINAL_PIN,
}
OUTPUTS = {"ACCEPTANCE.json", "ASSESSMENT.json", "REPORT.md", "EVIDENCE.sha256"}
FROZEN_INPUTS = ("RELEASE-ROW.tsv", "EDGE-HEADER.tsv", "RELEASE-SUBJECT.tsv", "RELEASE-OBJECT.tsv", "NODE-HEADER.tsv")


def check_input_bytes(inputs, data):
    for name in FROZEN_INPUTS:
        checked_value(core.sha(data[name]), inputs[name], "physical registered input")


def observer_hashes(text, roles):
    # The native report has one role per measured line. Other columns can lie
    # between the case-specific filename and its SHA-256.
    names = {key: re.compile(r"(?<![\w.-])(?:" + "|".join(re.escape(s) for s in aliases)
                             + r")(?![\w.-])", re.I) for key, (aliases, _) in roles.items()}
    found = {key: [] for key in names}
    for line in text.splitlines():
        hashes = re.findall(r"(?<![a-f0-9])[a-f0-9]{64}(?![a-f0-9])", line, flags=re.I)
        keys = [key for key, pattern in names.items() if pattern.search(line)]
        if hashes and keys:
            core.require(len(keys) == len(hashes) == 1, "Ambiguous independently bound writer role")
            found[keys[0]].append(hashes[0])
    for key, (_, expected) in roles.items():
        checked_value(found[key], [expected], "independently bound " + key)


def completed_commands(stream):
    entries = [json.loads(line) for line in stream.splitlines()]
    commands = [e["item"] for e in entries if e["type"] == "item.completed" and e["item"]["type"] == "command_execution"]
    checked_value(len({c["id"] for c in commands}), len(commands), "unique completed commands")
    counts = {}
    for command in commands:
        code = command["exit_code"]
        core.require(type(code) is int, "Unknown exit code")
        checked_value(command["status"], "completed" if code == 0 else "failed", "original command result")
        counts[code] = counts.get(code, 0) + 1
    return entries[0]["thread_id"], counts


def original_sources(data, refs, ordinal):
    task, regname = f"TASK-{ordinal}-01.md", f"REGISTRATION-{ordinal}-01.json"
    reg, ac, assess, rb, end = (json.loads(data[k]) for k in (regname, "ACCEPTANCE.json", "ASSESSMENT.json",
                                                              "READBACK.json", "COMPLETION.json"))
    checked_value(reg["ordinal"], ordinal, "original registration")
    for doc in (ac, assess, rb, end):
        checked_value(core.identify(doc), core.identify(reg), "original identity and ordinal")
    digest = refs["RELEASE-ROW.tsv"]["sha256"]
    checked_value(reg["original_release_row_sha256"], digest, "registered row")
    checked_value(assess["original_release_row_sha256"], digest, "assessed row")
    checked_value(ac["registered_row_sha256_verified_against_positive_manifest"], digest, "accepted row")
    checked_value(assess["acceptance_sha256"], refs["ACCEPTANCE.json"]["sha256"], "accepted native artifact")
    controls = {"control/" + name: refs[name]["sha256"] for name in (task, regname, "INPUTS.sha256")}
    checked_value(reg["task_sha256"], refs[task]["sha256"], "registered task")
    checked_value(reg["manifest_sha256"], refs["INPUTS.sha256"]["sha256"], "registered inputs")
    checked_value(ac["expected_sha256"], controls, "expected control digests")
    checked_value(ac["measured_sha256"], controls, "measured control digests")
    checked_value(ac["issuance_sha256"], refs["ISSUANCE.md"]["sha256"], "observed issuance")
    issued_with_scaffold(data[task], data["ISSUANCE.md"], controls)
    checked_value(ac["scientific_inspection_started"], False, "preinspection acceptance")
    inputs = members(data["INPUTS.sha256"])
    check_input_bytes(inputs, data)
    checked_value([ac[k] for k in ("distinct_regular_nonsymlink_positive_files", "expected_positive_files", "matching_input_sha256")],
                  [len(inputs)] * 3, "accepted original inputs")
    for key in ("registered_identity_and_row_digest_match", "evidence_file_input_entries_match_manifest"):
        checked_value(rb[key], True, "author readback " + key)
    checked_value((rb["result"], rb["positive_input_pins_verified"], rb["caller_control_pins_verified"]),
                  ("PASS", len(inputs), 3), "readback and source counts")
    verify_evidence_pins(data["EVIDENCE.sha256"], inputs, {k.removeprefix("control/"): v for k, v in controls.items()})
    for doc in (reg, assess, end):
        check_zero(doc, required=True)
        checked_value(doc["scientific_approval"], False, "formal scientific approval")
    checked_value(verify_pins(rb["files"], data, refs, OUTPUTS), OUTPUTS, "reopened measurements")
    expected = OUTPUTS | {"READBACK.json"}
    checked_value(verify_pins(end["measured_after_readback_sha256"], data, refs, expected), expected, "completed measurements")
    core.require(re.search(r"complete|verified|pass", end["outcome"], re.I) and
                 not re.search(r"fail|incomplete|not complete", end["outcome"], re.I), "Missing successful completion")
    edge = read_fields(data, "EDGE-HEADER.tsv", "RELEASE-ROW.tsv")
    checked_value(len(edge), 30, "full original release row")
    for k, val in edge.items():
        if val or k in assess["release_edge"]:
            checked_value(assess["release_edge"][k], val, "physical source field")
    for side in ("subject", "object"):
        node = read_fields(data, "NODE-HEADER.tsv", f"RELEASE-{side.upper()}.tsv")
        checked_value((len(node), node["id"]), (13, edge[side]), "both original endpoint rows")
    axes = check_source_axes(assess, {"categories": rb["categories"]})
    checked_value({k: sorted(v) for k, v in rb["details"].items()}, {k: sorted(v["details"]) for k, v in assess["axes"].items()},
                  "reopened detail keys")
    session, count = completed_commands(data["events.jsonl"])
    checked_value(count, {0: 40, 2: 2}, "complete native command inventory")
    check_terminal(data["events.jsonl"], data["NATIVE-FINAL.md"], session)
    return reg["occurrence_id"], digest, axes


def verify_native_local(campaign_root, ordinal, locator=None):
    from verified_native_task51_remaining_20261210 import attested_scope

    core.require(type(ordinal) is int and ordinal == ORIGINAL and locator is None, "Unenrolled original")
    files = source_paths(ordinal, evidence_name="EVIDENCE.sha256")
    data = {p.name: read_native(campaign_root, p) for p in files}
    checked_value(len(data), len(files), "unique source roles")
    refs = {k: {"sha256": core.sha(v)} for k, v in data.items()}
    for name, expected in ENROLLED.items():
        checked_value(refs[name]["sha256"], expected, "enrolled original source")
    final = data[f"INDEPENDENT-TASK51-{ordinal}-FINAL-01.md"].decode()
    observer_hashes(final, {
        "completion": (("COMPLETION.json", "completion"), refs["COMPLETION.json"]["sha256"]),
        "events": (("events.jsonl", "events"), refs["events.jsonl"]["sha256"]),
        "stderr": (("cli.stderr", "stderr"), refs["cli.stderr"]["sha256"]),
    })
    checked_value(core.sha(read_native(campaign_root, INDEX)), INDEX_PIN, "later common outer index")
    identifier, digest, axes = original_sources(data, refs, ordinal)
    scope = attested_scope(campaign_root, ordinal, FINAL_PIN)
    return checked_projection({
        **scope, "ordinal": ordinal, "occurrence_id": identifier, "row_sha256": digest, "categories": axes,
        "assessment_sha256": refs["ASSESSMENT.json"]["sha256"], "native_final_sha256": refs["NATIVE-FINAL.md"]["sha256"],
        "verified_file_count": len(files) + 3,
    }, ordinal)
