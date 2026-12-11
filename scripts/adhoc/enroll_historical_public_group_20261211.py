"""Enroll independently completed ordinary cases from an explicitly public locator index.

2026-12-11, EdgeMech #321. Check each archived public return against its exact
locator and an independently remeasured physical release row. Persist a single
control before processing a group. Inputs and generated census material are private.
"""

import argparse
import json
from pathlib import Path

from enroll_one_public_ordinary_20261211 import utc, valid_digest
from extend_ordinary_census_208_20261211 import ordinary_records
from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def finite_original(owner, entry, identity):
    n = identity["ordinal"]
    completion = owner["ordinary_completion"]
    native, outer, gates = owner["native_completion"], owner["outer_execution"], owner["counts_and_gates"]
    require(owner["visibility"] == "PUBLIC" and owner["record_type"] == "explicitly_public_finite_ordinary_completion_disposition"
            and type(owner["original"]) is int and owner["original"] == n
            and owner["eligibility"]["status"] == "ELIGIBLE_WITHIN_PINNED_RELEASE_SCOPE",
            "Different finite completion identity or public scope")
    exact_counts = [(completion["assessed_axes"], 6), (completion["required_detail_fields"], 19),
                    (completion["finite_original_count"], 1), (gates["finite_ordinary_completed_count_in_this_receipt"], 1),
                    (outer["exit_code"], 0)]
    for key in ["qualified_paired_or_calibration_credit", "production_credit", "new_scientific_credit_from_registration",
                "new_assessment_launched_by_registration"]:
        exact_counts.append((gates[key], 0))
    require(all(type(value) is int and value == expected for value, expected in exact_counts)
            and completion["status"] == entry["public_state"] == "COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS"
            and completion["rating_prose_published"] is False and completion["scientific_approval_granted"] is False
            and type(native["saved_final_bytes"]) is int and native["saved_final_bytes"] > 0
            and native["saved_final_and_native_response_equal"] is True
            and native["task_complete_utc"] == entry["native_completion_utc"]
            and utc(native["task_complete_utc"]) <= utc(outer["observation_utc"]) <= utc(owner["observed_clock_utc"]),
            "Incomplete or conflicting original acceptance")
    ordinary_records(owner, None, {n: identity}, pilot=True)
    return {k: owner[k] for k in ("ordinary_completion", "native_completion", "outer_execution", "exact_pins",
                                  "source_access_and_limits", "counts_and_gates")}


def checked_projection(entry, row, identity, axes, details, clock, pins, reviews, reading, status):
    ordinal, occurrence, row_hash = identity
    require(type(ordinal) is int and (ordinal, occurrence, row_hash) == tuple(row[k] for k in IDENTITY),
            "Original physical triple differs from public case")
    native, outer, code = clock
    require(type(axes) is int and axes == 6 and type(details) is int and details == 19
            and native == entry["native_completion_utc"] and utc(native) <= utc(outer)
            and ((type(code) is int and code == 0) or code == "EXIT_0"),
            "Incomplete public structure or terminal")
    require(all(valid_digest(h) for h in pins) and len(set(pins)) == len(pins) == 4,
            "Invalid independent or output pins")
    valid_source = {"PASS_BOUNDED", "PASS_BOUNDED_SOURCE_ARTIFACT_CONSISTENCY",
                    "PASS within source/artifact consistency scope; attributed-evidence condition retained"}
    valid_terminal = {"PASS_BOUNDED", "PASS_BOUNDED_NATIVE_TERMINAL_ARTIFACT_LINKAGE",
                      "BOUNDED_RUNTIME_TERMINAL_ARTIFACT_LINKAGE_PASS",
                      "PASS bounded native terminal and final-artifact linkage with recorded temporary report-backup removal"}
    require(len(reviews) == 2 and reviews[0] in valid_source and reviews[1] in valid_terminal,
            "Missing bounded source/runtime acceptance")
    if "case_state" in entry:
        require(status == entry["case_state"] and (status.startswith("ACCEPTED_") or status.startswith("ORDINARY_COMPLETED")
                or status.startswith("ONE_ORDINARY_SIX_AXIS_REVIEW_COMPLETED")), "Different accepted case disposition")
    else:
        expected = {"outer_status": code, "source_disposition": reviews[0], "runtime_disposition": reviews[1]}
        require(encoded(entry["public_state"]) == encoded(expected) and encoded(status) == encoded(expected),
                "Different mapped outer or independent disposition")
    require(bool(reading), "Missing documented reading scope")
    return {"axes": axes, "required_details": details, "native_completed": native, "outer_observed": outer,
            "outer_exit": code, "exact_pins": dict(zip(("assessment", "native_final", "independent_source", "independent_runtime"), pins)),
            "independent_dispositions": list(reviews), "documented_reader_extent": reading, "case_disposition": status}


def artifact_digests(artifacts):
    return [artifacts[key]["sha256"] for key in ("ASSESSMENT.json", "NATIVE-FINAL.md")]


def verify_credit(owner):
    if "credits" in owner:
        section, names = owner["credits"], ("formal_qualified_pairs_added", "calibration", "production")
    elif "counts" in owner:
        section, names = owner["counts"], ("formal_qualified_pairs_added", "calibration_credit", "production_credit")
    elif "finite_summary" in owner:
        section, names = owner["finite_summary"], ("formal_credit_added", "calibration_credit_added", "production_credit_added")
    else:
        section, names = owner["limits"], ("formal_qualified_pairs_added", "calibration_credit", "production_credit")
    require(all(type(section[k]) is int and section[k] == 0 for k in names), "Unexpected formal credit")


def indexed_original(owner, entry, row):
    n = row["ordinal"]
    require(owner["visibility"] in {"PUBLIC", "PUBLIC_STATUS_ONLY"}, "Public return visibility differs")
    verify_credit(owner)
    if "actual_assessment" in owner:
        case, review = owner["actual_assessment"], owner["independent_readback"]
        return checked_projection(entry, row, (owner["original"], owner["occurrence_id"], owner["release_row_sha256"]),
            case["six_saved_categories"], case["required_details"],
            (case["native_terminal_utc"], case["outer_observed_utc"], case["outer_status"]),
            [case["assessment_sha256"], case["native_final_sha256"], review["source_artifact_receipt_sha256"], review["runtime_receipt_sha256"]],
            [review["source_artifact_disposition"], review["runtime_disposition"]], owner["actual_source_extent"], entry["public_state"])
    if "case_milestone" in owner:
        case = owner["case_milestone"]
        reviews, clock, boundary = case["independent_reviews"], case["assessor"], case["input_boundary"]
        require(reviews["Root_final_acceptance"]["accepted_utc"] == entry["root_accepted_utc"]
                and reviews["runtime"]["native_final_matches_saved_bytes"] is True, "Different root or native confirmation")
        return checked_projection(entry, row, (case["original"], case["occurrence"], case["row_sha256"]),
            boundary["axis_count"], boundary["detail_count"],
            (clock["native_complete_utc"], clock["outer_observed_utc"], clock["outer_exit_code"]),
            artifact_digests(case["artifact_pins"]) + [reviews[k]["public_receipt"]["sha256"] for k in ("source_artifact","runtime")],
            [reviews[k]["result"] for k in ("source_artifact","runtime")], clock["source_extent"], case["status"])
    if "case_dispositions" in owner:
        (case,) = [c for c in owner["case_dispositions"] if c["identity"]["ordinal"] == n]
        identity = case["identity"]
        require(case["root_accepted_utc"] == entry["root_accepted_utc"] and case["root_acceptance_disposition"] == case["disposition"],
                "Different case acceptance")
        return checked_projection(entry, row, (identity["ordinal"], identity["occurrence"], identity["row_sha256"]),
            case["axes"], case["required_nonempty_details"],
            (case["native_completed_utc"], case["outer_observed_utc"], case["outer_exit_code"]),
            artifact_digests(case["artifact_pins"]) + [case["public_final_receipts"][k]["sha256"] for k in ("source","runtime")],
            [case["source_artifact_disposition"], case["runtime_disposition"]], case["actual_reader_extent"], case["disposition"])
    case = owner[f"case{n}"]
    assessor = case["assessor"]
    require(assessor["Root_acceptance"]["accepted_utc"] == entry["root_accepted_utc"], "Different owner acceptance")
    if "chronology" in assessor:
        clock, boundary = assessor["chronology"], assessor["structure"]
        native, details = clock["native_task_complete_utc"], boundary["nonempty_axis_specific_details"]
        arts = assessor["artifacts"]
        source, runtime = assessor["independent_source_artifact"], assessor["independent_runtime"]
        reviews = [source["public_receipt_sha256"], runtime["public_receipt_sha256"]]
        reading = assessor["actual_reading"]
    else:
        clock, boundary = assessor["runtime_clocks"], assessor["runtime_verified_structure"]
        native, details = clock["native_completed_utc"], boundary["details"]
        arts = assessor["output_artifact_pins"]
        source, runtime = assessor["independent_source_artifact_final"], assessor["independent_runtime_final"]
        reviews = [source["public_receipt"]["sha256"], runtime["receipt"]["sha256"]]
        reading = assessor["actual_reader_extent"]
    identity = tuple(case["identity"][k] for k in IDENTITY)
    return checked_projection(entry, row, identity, boundary["axes"], details,
        (native, clock["outer_observed_utc"], clock["outer_exit_code"]), artifact_digests(arts) + reviews,
        [source["disposition"], runtime["disposition"]], reading, case["status"])


def check_case(source_dir, entry, row):
    n = row["ordinal"]
    require(type(n) is int and type(entry["original"]) is int and entry["original"] == n
            and row["eligible"] is True and all(row[k] is False for k in
                ("already_observed", "historical_overlap", "frozen_overlap")), "Invalid physical membership")
    locator = entry["status_locator"]
    filename = Path(locator["path"]).name
    require(filename.startswith("PUBLIC-") and filename.endswith(".json") and valid_digest(locator["sha256"])
            and type(locator["bytes"]) is int and locator["bytes"] > 0, "Invalid public locator")
    raw = pinned(source_dir/filename, locator["sha256"])
    require(len(raw) == locator["bytes"], "Public byte length differs")
    source = json.loads(raw)
    if source.get("record_type") == "explicitly_public_finite_ordinary_completion_disposition":
        facts = finite_original(source, entry, row)
    else:
        facts = indexed_original(source, entry, row)
    result = {"physical_identity": {k: row[k] for k in IDENTITY}, "native_completion_utc": entry["native_completion_utc"],
              "locator": {"filename": filename, "sha256": locator["sha256"], "bytes": len(raw)},
              "locator_reading_limits": entry["limits"], "original_public_facts": facts}
    return result, raw


def complete_group(args, entries, sources, first, control):
    contract = json.loads(pinned(args.contract, args.contract_sha))
    group_bytes = pinned(args.physical, contract["physical_sha256"])
    rows = json.loads(group_bytes)["rows"]
    require({r["ordinal"] for r in rows} == entries.keys() and len(rows) == len(entries),
            "Physical set differs from locator return")
    prior_seal = pinned(args.prior/"HANDOFF.sha256", contract["prior_seal_sha256"])
    bindings = [line.split("  ", 1) for line in prior_seal.decode().splitlines()]
    pins = {name: sha256 for sha256, name in bindings}
    require(len(bindings) == len(pins), "Repeated predecessor binding")
    ne, na = contract["previous_exact"], contract["previous_authored"]
    require(type(ne) is int and type(na) is int and ne >= na > 0, "Invalid predecessor dimensions")
    old_names = [f"handoff/exact-{ne}.tsv", f"handoff/authored-{na}.tsv"]
    prior_exact, prior_authored = [pinned(args.prior/name, pins[name]) for name in old_names]
    check_authored_projection(prior_exact, prior_authored)
    header = pinned(args.header, HEADER).rstrip(b"\n").split(b"\t")
    raw_bytes = pinned(args.release_rows, contract["release_rows_sha256"])
    raw_by_hash = {sha(line): line for line in raw_bytes.splitlines(keepends=True)}
    require(len(raw_by_hash) == len(rows) == len(raw_bytes.splitlines())
            and set(raw_by_hash) == {r["row_sha256"] for r in rows}, "Different physical row bytes")
    exact, authored = prior_exact, prior_authored
    by_original, added, files = {}, [], {}
    for i, row in enumerate(sorted(rows, key=lambda r: r["ordinal"])):
        n = row["ordinal"]
        detail, raw = check_case(sources, entries[n], row)
        if n == first["physical_identity"]["ordinal"]:
            require(encoded(detail) == control and detail["physical_identity"] == first["physical_identity"],
                    "Case differs from verified historical pilot")
        by_original[str(n)] = detail
        files["handoff/public/" + detail["locator"]["filename"]] = raw
        fields = dict(zip(header, raw_by_hash[row["row_sha256"]].rstrip(b"\n").split(b"\t"), strict=True))
        primary = fields[b"primary_knowledge_source"].decode()
        require(primary.startswith("infores:"), "Missing released primary source")
        added.append("\t".join([str(row[k]) for k in IDENTITY] + [primary]) + "\n")
        exact = insert_original(exact, row, ne+i, b"authored")
        authored = insert_original(authored, row, na+i)
    check_authored_projection(exact, authored)
    numbers = {str(n).encode() for n in entries}
    for previous, current in [(prior_exact, exact), (prior_authored, authored)]:
        restored = b"".join(line for line in current.splitlines(keepends=True) if line.split(b"\t", 1)[0] not in numbers)
        require(restored == previous, "Predecessor recovery failed")
    files.update({
        "physical-pilot.json": pinned(args.physical_pilot, args.physical_pilot_sha),
        "historical-pilot.json": control, args.physical.name: group_bytes,
        "predecessor/HANDOFF.sha256": prior_seal,
        "predecessor/" + Path(old_names[0]).name: prior_exact,
        "predecessor/" + Path(old_names[1]).name: prior_authored,
        f"handoff/exact-{ne+len(rows)}.tsv": exact, f"handoff/authored-{na+len(rows)}.tsv": authored,
        "handoff/added-eight.tsv": "".join(added).encode(),
        "handoff/PUBLIC-LOCATOR-RETURN.json": pinned(args.locator, args.locator_sha),
        "handoff/public-source-runtime.json": encoded({"by_original": by_original}),
        "handoff/enrollment-contract.json": pinned(args.contract, args.contract_sha),
        "handoff/READBACK.md": pinned(args.note, contract["note_sha256"]),
        "release-rows.tsv": raw_bytes,
    })
    save_packet(args.out, files)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for name in ("source-dir", "locator", "physical-pilot", "out"):
        cli.add_argument("--"+name, required=True, type=Path)
    for name in ("locator-sha", "physical-pilot-sha"):
        cli.add_argument("--"+name, required=True)
    for name in ("prior", "physical", "header", "release-rows", "contract", "note"):
        cli.add_argument("--"+name, type=Path)
    cli.add_argument("--contract-sha")
    args = cli.parse_args()
    locator = json.loads(pinned(args.locator, args.locator_sha))
    entries = locator["existing_public_case_statuses"]
    by_id = {r["original"]: r for r in entries}
    require(locator["visibility"] == "PUBLIC_STATUS_ONLY" and len(entries) == len(by_id)
            and not set(by_id).intersection(locator["exact_new_scientific_originals"]),
            "Repeated original or incorrect historical scope")
    (row,) = json.loads(pinned(args.physical_pilot, args.physical_pilot_sha))["rows"]
    first, _ = check_case(args.source_dir, by_id[row["ordinal"]], row)
    control = encoded(first)
    if args.phase == "pilot":
        save_once(args.out/"historical-pilot.json", control)
        private_readback(args.out/"historical-pilot.json", control)
        print(sha(control))
        return
    require(pinned(args.out/"historical-pilot.json", sha(control)) == control, "Prior single-case check differs")
    complete_group(args, by_id, args.source_dir, first, control)


if __name__ == "__main__":
    main()
