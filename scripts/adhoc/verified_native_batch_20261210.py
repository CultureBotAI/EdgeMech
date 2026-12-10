"""Bind enrolled nonblind native output bundles to the September occurrence ledger, 2026-12-10.

Inputs are the tracked authority registry, immutable private case files and native independent
finals. Output preserves the author's six decisions and the reviewer's evidence/terminal scope.
"""

import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
import task19_deposit_assessments_20261210 as prior
from native_four_assessments_20261210 import native_field
from task18_deposit_assessments_20261210 import members

FORMAT = "edgemech-independently-verified-native-batch/v1"
REGISTRY = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "docs/reviews/nonblind-native-authorities-20261210.json"
    ).read_bytes()
)
CASES = {int(n): record for n, record in REGISTRY["cases"].items()}
TABLE_REGISTRY = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "docs/reviews/nonblind-native-table-authorities-20261210.json"
    ).read_bytes()
)
for _number, _record in TABLE_REGISTRY["cases"].items():
    core.require(int(_number) not in CASES, "Conflicting native authority enrollment")
    CASES[int(_number)] = _record
CERTIFICATES = Path(__file__).resolve().parents[2] / "docs/reviews/native-task41-45-certificates-20261210.json"
for registry_path in (CERTIFICATES, CERTIFICATES.with_name("native-task46-certificates-20261210.json"),
                      CERTIFICATES.with_name("native-task47-certificates-20261210.json"),
                      CERTIFICATES.with_name("native-task48-49-certificates-20261210.json"),
                      CERTIFICATES.with_name("native-task50-51-certificates-20261210.json")):
    for _number, _record in json.loads(registry_path.read_bytes())["cases"].items():
        core.require(int(_number) not in CASES, "Conflicting native certificate")
        CASES[int(_number)] = _record
PREDECESSOR = REGISTRY["required_predecessor"]
MODE = "prospective_nonblind_assessment"
AXES = ("claim", "literature", "relation", "subject_node", "object_node", "source_fidelity")


def check_number(value, expected, label):
    core.require(type(value) is int and value == expected, f"Different {label}")


def check_native_status(accept, readback, end):
    indicators = {
        "state": "accepted",
        "accepted": True,
        "registered_manifest_and_task_digest_match": True,
        "manifest_and_task_match_registration": True,
    }
    found = {k: accept[k] for k in indicators if k in accept}
    core.require(
        found
        and all(type(v) is type(indicators[k]) and v == indicators[k] for k, v in found.items()),
        "Missing or conflicting native acceptance",
    )
    if "checksum_check_exit_code" in accept:
        check_number(accept["checksum_check_exit_code"], 0, "input checksum exit")
    if "result" in readback or "status" in readback:
        core.require(
            readback.get("result", "pass") == "pass"
            and readback.get("status", "verified") == "verified",
            "Failed native readback",
        )
    else:
        checks = readback["checks"]
        core.require(checks and all(v is True for v in checks.values()), "Failed native checks")
    core.require(
        end.get("readback", {}).get("result", "pass") == "pass"
        and end.get("external_evidence_acquired", False) is False,
        "Failed completion or acquisition",
    )
    for field in ("new_acquisitions", "new_sources"):
        if field in end:
            check_number(end[field], 0, field)


def check_accepted_controls(accept, controls, number, row_hash, input_count):
    """Reconcile every native declaration with the exact controls used for this case."""
    manifest = controls["control/INPUTS.sha256"]
    task = controls[f"control/TASK-{number}-01.md"]
    registration = controls[f"control/REGISTRATION-{number}-01.json"]
    scalar_fields = {
        "registration_sha256": registration,
        "task_sha256": task,
        "manifest_sha256": manifest,
        "positive_manifest_sha256": manifest,
    }
    if "controls_sha256" in accept:
        core.require(accept["controls_sha256"] == controls, "Acceptance control inventory differs")
    else:
        core.require(
            "registration_sha256" in accept
            and "task_sha256" in accept
            and native_field(accept, "manifest_sha256", "positive_manifest_sha256") == manifest,
            "Incomplete acceptance control binding",
        )
    for key, expected in scalar_fields.items():
        if key in accept:
            core.require(accept[key] == expected, f"Different accepted {key}")
    if "readable_controls" in accept:
        core.require(
            sorted(accept["readable_controls"]) == sorted(controls),
            "Different accepted control paths",
        )
    if "registered_release_row_sha256" in accept:
        core.require(
            accept["registered_release_row_sha256"] == row_hash, "Different original accepted row"
        )
    for key in ("reviewer_input_regular_files", "positive_manifest_verified_files"):
        if key in accept:
            check_number(accept[key], input_count, key)
    if "measurements" in accept:
        observed = accept["measurements"]
        core.require(
            observed["registered_row_sha256_verified"] == row_hash,
            "Different original accepted row",
        )
        for key in ("manifest_entries", "named_regular_files", "sha256_checks_passed"):
            check_number(observed[key], input_count, key)
        check_number(observed["sha256_checks_failed"], 0, "failed input digests")


def check_terminal(
    authority, final, caller_record, filename, digest, number, identifier, row_hash, axes
):
    """Scope a shared index to its own case, or verify a single-final outer-exit addendum."""
    approval = final.split("\n\n")[1]
    caller, tool, clock = authority["caller"], authority["exit_tool"], authority["completed"]
    case_sections = re.split(r"(?m)^(\d+):\s*$", caller_record)
    if len(case_sections) > 1:
        selected = [v for k, v in zip(case_sections[1::2], case_sections[2::2]) if k == str(number)]
        core.require(len(selected) == 1, "Missing or repeated caller case")
        section = selected[0]
        observed = f"Root caller{caller} exit0/{tool}." in section
    else:
        section = caller_record
        observed = f"caller{caller} closed with exit0, tool {tool}." in section
    core.require(
        re.search(
            r"\bPASS at actual case-only input / source-bound artifact / native-terminal scope\b",
            approval,
        )
        and identifier in final
        and row_hash in final
        and "/".join(axes[k] for k in AXES) in final.replace(" ", "")
        and clock in final
        and clock in section
        and filename in section
        and digest in section
        and observed,
        "Independent scope, source identity, six categories or observed caller differs",
    )
    return approval, {"id": caller, "exit_code": 0, "tool": tool, "task_complete_utc": clock}


def check_correction(correction, final, final_sha, caller_record, refs, data):
    name = correction["file"]
    source = data[name].decode()
    old, new = correction["original"], correction["corrected"]
    core.require(
        old != new
        and old in final
        and final_sha in source
        and old in source
        and new in source
        and name in caller_record
        and refs[name]["sha256"] in caller_record
        and new in caller_record,
        "The signed-off correction must accompany its original final and caller record",
    )
    return {"receipt": refs[name], **{k: correction[k] for k in ("event", "original", "corrected")}}


def check_research(pins, readback, inputs):
    fields = native_field(pins, "files_sha256", "pins", "research_files_read")
    files = {}
    for key, value in fields.items():
        name = value.get("file", key) if isinstance(value, dict) else key
        files[name] = value["sha256"] if isinstance(value, dict) else value
    core.require(
        len(files) == len(fields) and files == inputs, "Evidence pins differ from registered inputs"
    )
    if "positive_manifest" in readback:
        manifest = readback["positive_manifest"]
        for key in (
            "expected_research_files",
            "regular_files_present",
            "research_files_reopened",
            "matching_sha256",
        ):
            check_number(manifest[key], len(inputs), key)
    else:
        core.require(
            native_field(readback, "reviewer_input_sha256", "reopened_input_sha256") == inputs,
            "Readback input hashes differ from the registered research files",
        )


def check_outputs(data, refs, readback, end, outputs, axes):
    reopened = native_field(readback, "reopened_outputs", "nonempty_authored_outputs_reopened")
    measured = {n: {"sha256": refs[n]["sha256"], "bytes": len(data[n])} for n in outputs}
    core.require(reopened == measured, "Reopened output bytes or hashes differ")
    closed = outputs | {"READBACK.json"}
    if "artifacts" in end:
        snapshot = end["readback"]
        # Some completions also enumerate themselves. The independent final pins that file.
        names = set(end["artifacts"])
        core.require(
            len(end["artifacts"]) == len(names)
            and names in (closed, closed | {"completion.json"})
            and snapshot["file"] == "READBACK.json"
            and snapshot["bytes"] == len(data["READBACK.json"])
            and snapshot["sha256"] == refs["READBACK.json"]["sha256"],
            "Completion does not bind the reopened outputs",
        )
    else:
        core.require(
            end["authored_outputs_reopened_before_completion"]
            == {n: refs[n]["sha256"] for n in closed}
            and end["readback_bytes"] == len(data["READBACK.json"]),
            "Completion hashes differ",
        )
    expected = {f"axes.{k}.category": v for k, v in axes.items()}
    if "enum_check" in readback:
        enums = readback["enum_check"]
        observed = {
            k: v["value"] for k, v in enums.items() if k.startswith("axes.") and v["valid"] is True
        }
        check_number(enums["paths_verified"], len(expected), "number of enum paths")
    else:
        observed = readback.get(
            "category_path_values_verified", readback["checks"].get("validated_enum_paths")
        )
    core.require(observed == expected, "Saved enum values differ from the author's six axes")


def verify(root, entry, row, read, details):
    number, identifier = core.identify(entry)
    authority = CASES[number]
    directory = authority.get("directory", REGISTRY["directory"])
    bundle, refs = prior.bundle(root, number, directory, {number: authority["bundle"]})
    core.require(
        entry["native"] == {"format": FORMAT, "bundle": bundle}
        and entry["case_pointer"] == ""
        and entry["source"] == refs["ASSESSMENT.json"],
        "Different registered native authority",
    )
    data = {n: read(root, ref) for n, ref in refs.items()}
    if "task50" in authority:
        from verified_native_task50_20261210 import verify as verify_task50

        result = verify_task50(data, refs, entry, row, details)
    elif "task49_paired" in authority:
        from verified_native_paired_json_20261210 import verify as verify_pair

        result = verify_pair(authority["task49_paired"], data, refs, entry, row, details)
    elif "task48_markdown" in authority:
        from verified_native_scaffold_index_20261210 import NAME
        from verified_native_scaffold_index_20261210 import verify as verify_scaffold_index
        from verified_native_task48_markdown_20261210 import verify as verify_task48

        result = verify_task48(authority["task48_markdown"], data, refs, entry, row, details)
        enrolled = {n for n, case in CASES.items() if "task48_markdown" in case}
        earlier = details["independent_disposition"]
        earlier["later_operator_caller"] = verify_scaffold_index(data[NAME].decode(), refs, number, earlier, enrolled)
    elif "task47_markdown" in authority:
        from verified_native_task47_markdown_20261210 import verify as verify_task47

        result = verify_task47(authority["task47_markdown"], data, refs, entry, row, details)
    elif "task46_markdown" in authority:
        from verified_native_task46_markdown_20261210 import verify as verify_markdown

        result = verify_markdown(authority["task46_markdown"], data, refs, entry, row, details)
    elif "certificate" in authority:
        from verified_native_certificate_20261210 import verify as verify_certificate

        profile = authority["certificate"]
        for reference in profile.get("supplements", {}).values():
            read(root, reference)
        result = verify_certificate(profile, data, refs, entry, row, details)
    else:
        result = None
    if result is not None:
        if "task47_outer" in authority:
            from verified_native_notification_20261210 import verify as verify_notification

            sources = authority["task47_outer"]
            scope = details["independent_disposition"]
            enrolled = {n for n, case in CASES.items() if case.get("task47_outer") == sources}
            scope["later_operator_caller"] = verify_notification(
                sources, read(root, sources["index"]).decode(), read(root, sources["addendum"]).decode(),
                number, scope, enrolled
            )
        if "task46_outer" in authority:
            from verified_native_certificate_20261210 import (
                confirm_observer_caller,
                observed_outer_399,
            )

            checkpoint = authority["task46_outer"]
            later = observed_outer_399(read(root, checkpoint), checkpoint, number)
            confirm_observer_caller(details["independent_disposition"], later)
            details["independent_disposition"]["later_operator_caller"] = later
        return result
    if "combined_observer" in authority:
        from verified_native_combined_observer_20261210 import verify as verify_combined

        return verify_combined(authority["combined_observer"], data, refs, entry, row, details)
    if "paper_pair" in authority:
        from verified_native_paper_pair_20261210 import verify as verify_paper_pair

        return verify_paper_pair(authority["paper_pair"], data, refs, entry, row, details)
    if "structured_comparison" in authority:
        from verified_native_structured_observer_20261210 import verify as verify_structured

        profile = authority["structured_comparison"]
        addendum = {role: json.loads(read(root, ref)) for role, ref in profile["metadata_addendum"].items()}
        return verify_structured(profile, data, refs, entry, row, details, addendum)
    if "comparison_review" in authority:
        from verified_native_comparison_review_20261210 import verify as verify_comparison

        return verify_comparison(authority["comparison_review"], data, refs, entry, row, details)
    if "outer_index" in authority:
        from verified_native_outer_index_20261210 import verify as verify_outer_index

        return verify_outer_index(authority["outer_index"], data, refs, entry, row, details)
    if "issued_review" in authority:
        from verified_native_issued_reviews_20261210 import verify as verify_issued

        return verify_issued(authority, data, refs, entry, row, details)
    if "receipt_table" in authority:
        from verified_native_table_20261210 import verify as verify_table

        return verify_table(authority, data, refs, entry, row, details)
    regname, task = f"REGISTRATION-{number}-01.json", f"TASK-{number}-01.md"
    (accept_name,) = [n for n in refs if n.casefold() == "acceptance.json"]
    reg, accept, pins, rb, end = [
        json.loads(data[n])
        for n in (regname, accept_name, "EVIDENCE-PINS.json", "READBACK.json", "completion.json")
    ]
    inputs = members(data["INPUTS.sha256"])
    row_hash = native_field(inputs, "RELEASE-ROW.tsv", "SEPTEMBER-ROW.tsv", "release-row.tsv")
    controls = {"control/" + n: refs[n]["sha256"] for n in ("INPUTS.sha256", regname, task)}
    core.require(
        all(core.identify(v) == (number, identifier) for v in (reg, accept, row, rb, pins, end))
        and json.loads(data["ASSESSMENT.json"]) == row
        and reg["original_release_row_sha256"]
        == end["original_release_row_sha256"]
        == row["original_release_row_sha256"]
        == row_hash
        and reg["state"]
        == accept["mode"]
        == end["mode"]
        == native_field(row, "mode", "review_mode")
        == MODE
        and end["status"] == "complete"
        and reg["manifest_sha256"] == refs["INPUTS.sha256"]["sha256"]
        and reg["task_sha256"] == refs[task]["sha256"]
        and set(reg["readable_controls"]) == set(controls)
        and native_field(
            rb, "control_sha256", "controls_from_case_sha256", "reopened_controls_sha256"
        )
        == controls,
        "Different native registration, input authority, completion or original",
    )
    check_native_status(accept, rb, end)
    check_accepted_controls(accept, controls, number, row_hash, len(inputs))
    for v in (reg, accept, rb, row, end):
        prior.check_zero(v, required=v is reg or v is accept or v is end)
        core.require(v.get("origin", "M5") == "M5", "Contradictory source origin")
    for value in (
        reg["new_literal_quote_allowance"],
        accept["new_literal_quote_allowance"],
        native_field(end, "new_literal_quotations", "new_quotations"),
    ):
        check_number(value, 0, "quotation count")
    check_number(reg["research_files"], len(inputs), "registered research count")
    check_research(pins, rb, inputs)
    axes = core.categories(row["axes"])
    for axis in row["axes"].values():
        core.require(
            axis["reasoning"]
            and native_field(axis, "locators", "evidence", "evidence_locators")
            and native_field(axis, "uncertainty", "limits"),
            "Incomplete author evidence",
        )
    outputs = {accept_name, "ASSESSMENT.json", "EVIDENCE-PINS.json", "REPORT.md"}
    check_outputs(data, refs, rb, end, outputs, axes)
    (final_name,) = [n for n in refs if n.endswith("-FINAL-19-01.md")]
    (prospective,) = [n for n in refs if n.endswith("-INPUT-CALLER-19-01.md")]
    final = data[final_name].decode()
    caller_name = authority["caller_record"]
    caller_record = data[caller_name].decode()
    for n in outputs | {"READBACK.json", "completion.json", "NATIVE-FINAL.md"}:
        core.require(
            final.splitlines().count(f"{n} {refs[n]['sha256']}") == 1,
            "Different independent output table",
        )
    core.require(refs[prospective]["sha256"] in final, "Missing prospective qualification")
    approval, caller = check_terminal(
        authority,
        final,
        caller_record,
        final_name,
        refs[final_name]["sha256"],
        number,
        identifier,
        row_hash,
        axes,
    )
    disposition = {
        "independent_final": refs[final_name],
        "prospective_review": refs[prospective],
        "caller_record": refs[caller_name],
        "verdict": approval,
        "caller": caller,
        "registered_research_inputs": len(inputs),
        "evidence_pins": refs["EVIDENCE-PINS.json"],
        "literature": row["axes"]["literature"],
        "source_fidelity": row["axes"]["source_fidelity"],
        "relation_basis": row["axes"]["relation"],
    }
    if "correction" in authority:
        disposition["correction"] = check_correction(
            authority["correction"], final, refs[final_name]["sha256"], caller_record, refs, data
        )
    details["independent_disposition"] = disposition
    return row_hash, axes
