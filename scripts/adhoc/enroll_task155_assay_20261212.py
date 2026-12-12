"""Join the Task155 public terminal and retained source to a single September census row.

EdgeMech #321, 2026-12-12. Authenticate one persisted enrollment control, then
extend the sealed Task154 physical and authored ledgers. All output stays private.
"""
import argparse
import json
from pathlib import Path

from enroll_historical_public_group_20261211 import encoded
from enroll_one_public_ordinary_20261211 import public_readback, require_fields, utc, valid_digest
from enroll_task154_four_20261212 import OUTPUTS
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY

ORDINAL = 2906554
OWNER = "b465a88b6e703d0bb34123837bc779c85dd0811ce8d82a3093934bde38532467"
PILOT = "68c5ed8ebffeb19f20aaa35a0aa1e9caad6ee05893863f41b706107f66b0d2c7"
PRIOR = "dbc474d32adc8df05495b68c2759f47ba75b76c9cd757192d173422c4cbf30d9"
SOURCE = "PASS_WITH_BOUNDED_SUPPLIED_SOURCES"
RUNTIME = "PASS_ACTUAL_NATIVE_TERMINAL_PERSISTED_SIX_AXIS_CONTRACT_AND_FULL_SELF_READBACK"


def parse_manifest(raw):
    rows = [line.split("  ") for line in raw.decode().splitlines()]
    by_name = {name: digest for digest, name in rows}
    require(len(rows) == len(by_name) and all(valid_digest(h) for h in by_name.values()), "Invalid manifest")
    return by_name


def check_group(root, case, row, header, raw, src, run):
    base = root / "assay-metadata-process-remainder-20261211"
    group = parse_manifest(pinned(base / "HANDOFF.sha256", case["case_handoff_sha256"]))
    name = "NEUTRAL-2906554.sha256"
    require(group[name] == case["neutral_manifest_sha256"], "Different neutral manifest in group")
    neutral = parse_manifest(pinned(base / name, group[name]))
    members = {}
    for path, digest in neutral.items():
        name = Path(path).name
        require(path == "neutral-2906554/" + name and group[path] == digest, "Different neutral source")
        members[name] = pinned(base / path, digest)
    pins = {name: {"name": name, "bytes": len(body), "sha256": sha(body)} for name, body in members.items()}
    require(src["source_pins"] == [pins[name] for name in sorted(pins)]
            and run["input_sha256"] == {k: p["sha256"] for k, p in pins.items()}, "Different neutral reader inputs")
    require_fields(json.loads(members["IDENTITY.json"]), **{k: row[k] for k in IDENTITY})
    require(members["RELEASE.tsv"] == header + raw and sha(members["RELEASE.tsv"]) == case["neutral_release_file_sha256"],
            "Different retained release copy")
    size = sum(map(len, members.values()))
    require((len(members), size) == (11, 7175), "Different source count or size")
    prep, reader = (case["source_extent_by_reader"][k] for k in ("preparation-worker-01", "scientific_assessor"))
    require_fields(prep, whole_files=len(members), source_bytes=size, original_groups=2,
                   original_calls_delivering_sources=1, all_exact=True, original_source_truncation=False)
    require_fields(reader, files_read_in_full=len(members), total_original_bytes=size, source_call_count=2,
                   source_command_result_count=4, all_deliveries_equal_frozen_bytes=True, observed_source_truncation=False,
                   source_recovery_required=False, external_article_abstract_or_full_upstream_reads=False, source_GET=False)
    return pins


def check_case(root, owner, row, header, raw):
    case = owner["case"]
    require_fields(row, ordinal=ORDINAL, eligible=True, already_observed=False, historical_overlap=False, frozen_overlap=False)
    require_fields(case, original=ORDINAL, physical_release_line=ORDINAL+1, occurrence=row["occurrence_id"],
                   release_row_sha256=sha(raw), status="RECORDED_ORDINARY_COMPLETION_WITH_SOURCE_AND_RUNTIME_LIMITS",
                   scientific_terminal="COMPLETE", outer_exit_code=0, exact_outer_exit_utc="UNKNOWN",
                   ordinary_completion_delta=1, formal_credit_delta=0, production_credit_delta=0,
                   original_gates_waived=False, canonical_save_or_rerun=False,
                   independent_source_disposition=SOURCE, independent_runtime_disposition=RUNTIME)
    require_fields(case["assessment_scope"], axes=6, required_details=19, nonempty_detail_values=19,
                   literal_blank_detail_values=0, all_category_values_permitted=True)
    src, run = case["independent_public_source_record"], case["independent_public_runtime_record"]
    public_readback(src, case["source_artifact_readback"])
    public_readback(run, case["independent_runtime_readback"])
    require_fields(src, task=155, original_ordinal=ORDINAL, status=SOURCE, scientific_credit_added=0,
                   production_credit_added=0, calibration_credit_added=0)
    require_fields(run, task=155, original=ORDINAL, disposition=RUNTIME, ordinary_completion_observed=True,
                   formal_credit=0, production_credit=0, self_readback=case["self_readback"])
    require_fields(run["terminal"], native_task_complete_observed=True, root_outer_exit_code=0, events_turn_completed=1,
                   events_turn_failed=0, exact_outer_exit_utc="UNKNOWN", native_final_saved_and_matches_actual_final=True)
    require(src["owner"] != run["owner"] and src["source_access_limits"] and run["limits"], "Missing reader limits")
    require(set(case["artifact_pins"]) == set(src["artifact_pins"]) == set(run["outputs"]) == OUTPUTS,
            "Different public output roster")
    for name, pin in case["artifact_pins"].items():
        require(valid_digest(pin["sha256"]) and type(pin["bytes"]) is int and pin["bytes"] > 0, "Invalid output pin")
        require_fields(src["artifact_pins"][name], name=name, **pin)
        require_fields(run["outputs"][name], mode="0400" if name == "ISSUANCE.md" else "0600", **pin)
    pins = check_group(root, case, row, header, raw, src, run)
    clocks = case["native_clocks"]
    times = [case["reservation_utc"], clocks["native_task_started_utc"], clocks["actual_prompt_utc"],
             clocks["acceptance_reopen_result_utc"], clocks["first_full_source_call_utc"], *clocks["source_results_utc"],
             clocks["native_task_complete_utc"], clocks["root_outer_receipt_utc"], owner["saved_utc"]]
    require(sorted(map(utc, times)) == list(map(utc, times)), "Different terminal chronology")
    fields = dict(zip(header.decode().rstrip("\n").split("\t"), raw.decode().rstrip("\n").split("\t"), strict=True))
    require(len(fields) == 30 and fields["primary_knowledge_source"] == "infores:assay-metadata", "Different release source")
    return {"physical_identity": {k: row[k] for k in IDENTITY}, "primary_knowledge_source": fields["primary_knowledge_source"],
            "neutral_member_sha256": {k: p["sha256"] for k, p in pins.items()}, "public_case": case}


def check_owner(owner):
    require_fields(owner, task=155, classification="EXPLICITLY_PUBLIC_TASK155_COMBINED_FINAL_OWNER_RETURN",
                   disposition="ONE_ORDINARY_SIX_AXIS_COMPLETION_AND_EIGHT_DATED_OPERATOR_REGISTRATIONS")
    require_fields(owner["boundaries"], new_ordinary_completions=1, operator_registrations=8,
                   distinct_operator_packet_scopes=7, shared_coverage_registered_in_two_owner_lanes=True,
                   formal_qualified_pair_increment=0, live_scheduler_mutation=False, other_case_or_comparator_allocation=False)
    public_readback(owner["independent_224_record"], owner["independent_224_public_readback"])
    require_fields(owner["independent_224_record"], formal_credit=0, new_scientific_reviews=0, production_credit=0)
    census, sources = owner["operator_census224"], owner["operator_source321"]
    require(len(census) == 3 and len(sources) == 5 and len({v["receipt"]["sha256"] for v in census + sources}) == 8,
            "Unexpected dated registration receipts")
    for reg in census + sources:
        pin = reg["receipt"]
        require(valid_digest(pin["sha256"]) and pin["bytes"] > 0 and reg["status"].startswith("REGISTERED_")
                and utc(reg["registered_utc"]) <= utc(owner["saved_utc"]), "Invalid registration metadata")


def enroll(args):
    out = args.out
    owner_raw = pinned(args.owner_return, OWNER)
    owner = json.loads(owner_raw)
    check_owner(owner)
    control_raw = pinned(out / "physical-pilot.json", PILOT)
    row, = json.loads(control_raw)["rows"]
    header = pinned(out / "workflow/release-header.tsv", HEADER)
    raw = pinned(out / "workflow/release-2906554.tsv", row["row_sha256"])
    facts = check_case(args.root, owner, row, header, raw)
    checked = encoded(facts)
    pilot = out / "enrollment-pilot.json"
    if args.phase == "pilot":
        save_once(pilot, checked)
        private_readback(pilot, checked)
        print(sha(checked))
        return
    require(valid_digest(args.pilot_sha256) and pinned(pilot, args.pilot_sha256) == checked,
            "Different persisted enrollment control")
    prior = args.root / "task154-census-273-20261212"
    seal = pinned(prior / "HANDOFF.sha256", PRIOR)
    pins = parse_manifest(seal)
    exact = pinned(prior / "handoff/exact-764.tsv", pins["handoff/exact-764.tsv"])
    authored = pinned(prior / "handoff/authored-273.tsv", pins["handoff/authored-273.tsv"])
    check_authored_projection(exact, authored)
    new_exact = insert_original(exact, row, 764, b"authored")
    new_authored = insert_original(authored, row, 273)
    check_authored_projection(new_exact, new_authored)
    for after, before in ((new_exact, exact), (new_authored, authored)):
        require(b"".join(line for line in after.splitlines(keepends=True) if int(line.split(b"\t", 1)[0]) != ORDINAL)
                == before, "Different predecessor after removing enrolled original")
    added = "\t".join([*(str(row[k]) for k in IDENTITY), facts["primary_knowledge_source"]]) + "\n"
    save_packet(out, {
        "physical-pilot.json": control_raw, "enrollment-pilot.json": checked, "release-2906554.tsv": raw,
        "predecessor/HANDOFF.sha256": seal, "predecessor/exact-764.tsv": exact, "predecessor/authored-273.tsv": authored,
        "handoff/PUBLIC-TASK155-RETURN.json": owner_raw, "handoff/exact-765.tsv": new_exact,
        "handoff/authored-274.tsv": new_authored, "handoff/added-one.tsv": added.encode(),
        "handoff/public-source-runtime.json": encoded({"by_original": {str(ORDINAL): facts}}),
        "handoff/READBACK.md": pinned(args.note, args.note_sha256),
    })


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "owner-return", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--pilot-sha256")
    cli.add_argument("--note", type=Path)
    cli.add_argument("--note-sha256")
    args = cli.parse_args()
    if args.phase == "full":
        require(args.note is not None and valid_digest(args.note_sha256), "Full requires the pinned readback note")
    enroll(args)
