"""Enroll four Task154 ordinary terminals against the September release and Task153 census.

EdgeMech #321, 2026-12-12. Verify one saved physical/neutral/public return first,
then emit a private lossless four-original successor and per-case qualifications.
"""
import argparse
import json
from pathlib import Path

from enroll_historical_public_group_20261211 import encoded
from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc, valid_digest
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY

OWNER = "151a386a077ac5fa0a56509cfbb15aa75a93bc627a309e998b9371b4f66fff9f"
PILOT = "61288883d6cf684bb858477eadfb7354ea4782accf95407c4a6c7e9fc4d3f1a1"
PRIOR = "846db4c50de95f1afab05cbb9fec6d9c70a5dfb4cc9a87c4965d75e4ecbe3fd7"
ORDINALS = [7611, 7614, 7625, 14818637]
SOURCE_OK = "PASS_WITH_RECORDED_ACCESS_LIMITS"
WHOLE = "PASS_ACTUAL_NATIVE_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_WITH_WHOLE_SELF_READBACK"
# Original => (nonempty details, blanket operational value, independent source and runtime dispositions)
QUALIFICATIONS = {
    7611: (18, "UNKNOWN", SOURCE_OK, WHOLE),
    7614: (19, False, SOURCE_OK, "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_SELECTED_SELF_READBACK_ONLY"),
    7625: (19, False, "PASS_SOURCE_CORRESPONDENCE_WITH_OPERATIONAL_QUALIFICATION",
           "BOUNDED_COMPLETION_PERSISTED_CONTRACT_WITH_DISCLOSED_EDITOR_OPERATION"),
    14818637: (19, True, SOURCE_OK, WHOLE),
}
OUTPUTS = {"ACCEPTANCE.json", "ASSESSMENT.json", "COMPLETION.json", "ISSUANCE.md", "NATIVE-FINAL.md",
           "READBACK.json", "REPORT.md", "cli.stderr", "events.jsonl"}


def check_receipt(pin, basename, field="path"):
    require(Path(pin[field]).name == basename and valid_digest(pin["sha256"])
            and type(pin["bytes"]) is int and pin["bytes"] > 0, "Different public receipt or size")


def check_case_qualifications(case, n):
    filled, operational, source, runtime = QUALIFICATIONS[n]
    require_fields(case, unqualified_full_operational_compliance_asserted=operational)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_detail_values=filled,
                   literal_blank_detail_values=19-filled, all_category_values_permitted=True)
    require_fields(case["independent_dispositions"], source_artifact=source, native_runtime=runtime)
    require_fields(case["self_readback_scope"], whole_assessment_model_visible_json_equals_saved=n != 7614,
                   all_six_axes_nineteen_details_model_visible=n != 7614, seven_saved_hash_links_verified=True,
                   native_final_matches_saved=True, native_final_has_completion_hash=n != 7614)


def check_terminal(case, n):
    require_fields(case, original=n, physical_line=n+1, preflight_disposition="ELIGIBLE_NO_COLLISION_IDENTIFIED_IN_DOCUMENTED_FINITE_SCOPE",
                   reservation_status="EXCLUSIVE_PREPARATION_RESERVATION_SAVED", native_terminal_status="COMPLETE",
                   status="RECORDED_ORDINARY_COMPLETION_WITH_SOURCE_AND_RUNTIME_LIMITS", outer_exit_code=0,
                   exact_outer_finish_utc="UNKNOWN", ordinary_completion_delta=1, formal_credit_delta=0,
                   production_credit_delta=0, private_scientific_prose_or_ratings_exported=False)
    check_case_qualifications(case, n)
    for field, label in (("source_independent_receipt", f"SOURCE-ARTIFACT-COMPLETION-{n}"),
                         ("runtime_independent_receipt", f"ACTUAL-TERMINAL-{n}-INDEPENDENT"),
                         ("actual_startup_receipt", f"ACTUAL-STARTUP-{n}-INDEPENDENT"),
                         ("preparation_ready_receipt", f"PREPARATION-READY-{n}-INDEPENDENT"),
                         ("caller_admission_receipt", f"PACKET-CALLER-{n}-ADMISSION-INDEPENDENT")):
        check_receipt(case[field], f"PUBLIC-TASK154-{label}-01.json")
    require(case["source_independent_receipt"]["sha256"] != case["runtime_independent_receipt"]["sha256"]
            and valid_digest(case["reservation_sha256"]) and set(case["artifact_pins"]) == OUTPUTS,
            "Different independent receipts, reservation or output roster")
    for name, pin in case["artifact_pins"].items():
        check_receipt(pin, name, "basename")
    delivery, clocks = case["actual_assessor_source_extent"], case["native_start_and_completion"]
    results = [delivery["first_three_result_utc"], delivery["remaining_nine_result_utc"]] if n == 14818637 else [delivery["result_utc"]]
    require_fields(clocks, source_results_utc=results, exact_outer_exit_utc="UNKNOWN", exact_acceptance_file_write_utc="UNKNOWN")
    order = [case["reservation_utc"], clocks["native_task_started_utc"], clocks["actual_prompt_utc"],
             clocks["literal_acceptance_write_call_utc"], clocks["acceptance_write_result_utc"], clocks["acceptance_reopen_result_utc"],
             clocks["first_full_source_call_utc"], *results, clocks["measured_completion_utc"], clocks["completion_write_result_utc"],
             clocks["native_task_complete_utc"], clocks["root_outer_receipt_utc"]]
    times = list(map(utc, order))
    require(times == sorted(times) and case["runtime_limits"] and case["source_limits"], "Different event order or limits")


def check_case(root, case, row, header, raw):
    n = row["ordinal"]
    require(row["eligible"] is True and all(row[k] is False for k in ("already_observed", "historical_overlap", "frozen_overlap"))
            and sha(raw) == row["row_sha256"], "Different physical original or eligibility")
    require_fields(case["physical_identity"], **{k: row[k] for k in IDENTITY})
    check_terminal(case, n)
    base = (root / "gtdb-metatraits-broad-14818637-20261211" if n == 14818637 else
            root / "remaining-ec-input-source-packets-20261211" / "v2" / str(n))
    pin = case["neutral_manifest"]
    check_receipt(pin, "NEUTRAL.sha256")
    manifest = pinned(base / "NEUTRAL.sha256", pin["sha256"])
    require(len(manifest) == pin["bytes"], "Different local neutral manifest size")
    members = {}
    for line in manifest.decode().splitlines():
        token, name = line.split("  ")
        require(Path(name).parent == Path("neutral") and name not in members, "Repeated or invalid neutral member")
        members[name] = pinned(base / name, token)
    if n == 14818637:
        identity = json.loads(members["neutral/IDENTITY.json"])
        require_fields(identity, **{k: row[k] for k in IDENTITY})
        require(members["neutral/RELEASE.tsv"] == header + raw, "Different neutral release wrapper")
    else:
        identity = json.loads(members["neutral/SOURCE.json"])
        require_fields(identity, ordinal=n, occurrence_id=row["occurrence_id"])
        require_fields(identity["release"], ordinal=n, physical_line=n+1, row_sha256=sha(raw),
                       row=raw.decode(), header=header.decode())
    size = sum(map(len, members.values()))
    require_fields(case, neutral_input_count=len(members))
    require_fields(case["actual_assessor_source_extent"], reader="scientific assessor", files_read_in_full=len(members),
                   total_original_bytes=size, all_deliveries_equal_frozen_bytes=True, observed_source_truncation=False,
                   source_recovery_required=False, source_GET=False, external_article_abstract_or_full_upstream_reads=0)
    require(len(header.rstrip(b"\n").split(b"\t")) == 30 and raw.endswith(b"\n"), "Different release field count")
    fields = dict(zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True))
    return {"physical_identity": case["physical_identity"], "primary_knowledge_source": fields[b"primary_knowledge_source"].decode(),
            "neutral_member_sha256": {k: sha(value) for k, value in members.items()}, "public_case": case}


def enroll(args):
    out = args.out
    owner_raw = pinned(args.owner_return, OWNER)
    owner = json.loads(owner_raw)
    require_fields(owner, task=154, classification="PUBLIC_TASK154_COMBINED_FINAL_OWNER_RETURN", originals=ORDINALS,
                   disposition="FOUR_DISTINCT_NATIVE_REVIEW_TERMINALS_AND_ONE_BOUNDED_SOURCE_REGISTRATION",
                   pending_required_scientific_checks=[])
    require_fields(owner["boundaries"], new_ordinary_completions=4, new_formal_qualified_pairs=0, new_production_credit=0,
                   source_registrations=1, source_registration_scientific_increment=0, operator_material_passed_to_assessors=False)
    cases = {c["original"]: c for c in owner["cases"]}
    require(len(owner["cases"]) == len(cases) == 4 and list(cases) == ORDINALS, "Different terminal set")
    header = pinned(out / "workflow/release-header.tsv", HEADER)
    pilot_bytes = pinned(out / "physical-pilot.json", PILOT)
    pilot, = json.loads(pilot_bytes)["rows"]
    require(pilot["ordinal"] == ORDINALS[0], "Different physical control")
    raw = pinned(out / "workflow/release-7611.tsv", pilot["row_sha256"])
    checked = encoded(check_case(args.root, cases[7611], pilot, header, raw))
    control = out / "enrollment-pilot.json"
    if args.phase == "pilot":
        save_once(control, checked)
        private_readback(control, checked)
        print(sha(checked))
        return
    require(pinned(control, args.pilot_sha256) == checked, "Different persisted enrollment control")
    four = pinned(out / "physical-four.json", args.physical_sha256)
    rows = json.loads(four)["rows"]
    require([r["ordinal"] for r in rows] == ORDINALS and rows[0] == pilot, "Different physical group or pilot")
    prior = args.root / "task153-census-269-20261212"
    seal = pinned(prior / "HANDOFF.sha256", PRIOR)
    prior_pins = {name: h for h, name in (line.split("  ") for line in seal.decode().splitlines())}
    exact_name, authored_name = "handoff/exact-760.tsv", "handoff/authored-269.tsv"
    exact = old_exact = pinned(prior / exact_name, prior_pins[exact_name])
    authored = old_authored = pinned(prior / authored_name, prior_pins[authored_name])
    check_authored_projection(exact, authored)
    files = {"physical-pilot.json": pilot_bytes, "enrollment-pilot.json": checked, "physical-four.json": four,
             "predecessor/HANDOFF.sha256": seal, "predecessor/exact-760.tsv": exact, "predecessor/authored-269.tsv": authored,
             "handoff/PUBLIC-TASK154-RETURN.json": owner_raw}
    additions, by_original = [], {}
    for i, row in enumerate(rows):
        n = row["ordinal"]
        raw = pinned(out / f"workflow/release-{n}.tsv", row["row_sha256"])
        facts = check_case(args.root, cases[n], row, header, raw)
        require(utc(cases[n]["native_start_and_completion"]["root_outer_receipt_utc"]) <= utc(owner["saved_utc"]),
                "Owner return predates terminal receipt")
        files[f"release-{n}.tsv"] = raw
        by_original[str(n)] = facts
        additions.append("\t".join([*(str(row[k]) for k in IDENTITY), facts["primary_knowledge_source"]])+"\n")
        exact = insert_original(exact, row, 760+i, b"authored")
        authored = insert_original(authored, row, 269+i)
    check_authored_projection(exact, authored)
    for successor, predecessor in ((exact, old_exact), (authored, old_authored)):
        require(b"".join(line for line in successor.splitlines(keepends=True) if int(line.split(b"\t", 1)[0]) not in ORDINALS)
                == predecessor, "Different predecessor after removing additions")
    reg = owner["source321"]
    public_readback(reg["registration"], reg["registration_receipt"])
    public_readback(reg["readback"], reg["owner_saved_readback"])
    require_fields(reg["registration"]["actions"], new_scientific_cases=0, new_review_credit=0, formal_credit=0, production_credit=0)
    require_fields(reg["readback"]["uptake"], file=Path(reg["registration_receipt"]["path"]).name,
                   bytes=reg["registration_receipt"]["bytes"], sha256=reg["registration_receipt"]["sha256"])
    files.update({"handoff/exact-764.tsv": exact, "handoff/authored-273.tsv": authored, "handoff/added-four.tsv": "".join(additions).encode(),
                  "handoff/public-source-runtime.json": encoded({"by_original": by_original}),
                  "handoff/READBACK.md": pinned(args.note, args.note_sha256)})
    save_packet(out, files)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for key in ("root", "out", "owner-return"):
        cli.add_argument("--"+key, type=Path, required=True)
    cli.add_argument("--pilot-sha256")
    cli.add_argument("--physical-sha256")
    cli.add_argument("--note", type=Path)
    cli.add_argument("--note-sha256")
    opts = cli.parse_args()
    if opts.phase == "full":
        require(opts.note is not None and all(valid_digest(h) for h in (opts.pilot_sha256, opts.physical_sha256, opts.note_sha256)),
                "Supply all three group verification hashes and the note")
    enroll(opts)
