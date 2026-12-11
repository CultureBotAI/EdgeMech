"""Add Task107's one public completion to M1's eligible census, 2026-12-11.

Use the Task104 documented physical reader with ordinal 6779076 first. Supply
the private evidence root and local public return. All writes are private and
idempotent. Only public correspondence metadata is read from the final return.
"""

import argparse
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, require, sha
from review_coverage_by_source_20261211 import IDENTITY

FINAL = "0c14ab0a1fcd498bf3ded5f25564c1fbd673f54d5398870b250bf96e107706ac"
PILOT = "c4226d30c4c00be41b6bbf0e664c77deb8d7a16cd77e041132cc089771f9e5eb"
EXACT = "fd157f0568685fa371d8661693f306f2c31a1d54d4b629e3b0092f43df3dc72a"
AUTHORED = "3473d36810a6b7326ef058122bdc2e1f91792b6c4d1611b07e4e57078f75d1c5"
ACCEPTED = "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"


def check_final(owner):
    (case,) = owner["cases"]
    counts = owner["counts"]
    root, source, runtime = (
        case["root_acceptance"],
        case["source_artifact_completion02"],
        case["runtime_terminal02"],
    )
    failed, start = case["failed_initialization01"], case["actual_startup02"]
    require(
        owner["task"] == 107
        and owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and case["selected_revision"] == "02"
        and counts["failed_initialization_attempts"] == failed["outer_exit"] == 1
        and failed["same_original_not_counted_twice"] is True
        and failed["preserved"] is True
        and failed["events_bytes"]
        == failed["native_final_bytes"]
        == failed["scientific_completion_count"]
        == 0
        and failed["saved_acceptance_present"] is False
        and failed["scientific_artifacts_present"] is False,
        "First attempt or selected successor differs",
    )
    require(
        case["state"] == root["disposition"] == ACCEPTED
        and source["disposition"]
        == "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE_WITH_RETAINED_DELIVERY_LIMIT"
        and runtime["disposition"]
        == "PASS_BOUNDED_ACTUAL_RUNTIME_TERMINAL_AND_ARTIFACT_LINKAGE_WITH_RETAINED_DELIVERY_LIMITS"
        and root["ordinary_unique_originals_accepted_in_this_receipt"]
        == counts["ordinary_unique_originals_completed_and_accepted"]
        == counts["scientifically_completed_successor_attempts"]
        == 1
        and counts["old3422831_new_assessment"]
        == counts["scientific_approval"]
        == counts["new_formal_qualified_pairs"]
        == counts["calibration_credit"]
        == counts["production_credit"]
        == 0
        and runtime["native_turn_completed"] is True
        and runtime["native_final_matches_actual_final_message_exactly"] is True
        and runtime["outer_result"]["exit_code"] == 0
        and runtime["clocks"]["exact_outer_exit_utc"] is None
        and source["input_and_control_preservation_verified"] is True
        and source["category_count_verified"] == runtime["axes_count"] == 6
        and source["required_nonempty_detail_count_verified"]
        == runtime["required_detail_count"]
        == 19
        and len(source["input_sha256"])
        == source["input_count"]
        == runtime["positive_file_count"]
        == 23
        and source["control_count"]
        == runtime["control_count"]
        == len(runtime["control_sha256"])
        == 3
        and len(runtime["output_sha256"]) == 9,
        "Public source, outcome or runtime differs",
    )
    access, clocks = source["actual_source_extent"], runtime["clocks"]
    require(
        access["article_abstracts_read"] == access["article_bodies_read_in_selected_part"] == 1
        and access["article_bodies_read_completely"] == access["article_page_images_read"] == 0
        and access["whole_original_tool_delivery_text_files"] == 21
        and access["non_pdf_input_files"] == 22
        and runtime["reader_extent"]["whole_paper_reading_claimed"] is False
        and start["native_started_utc"] == clocks["native_started_utc"]
        and start["preacceptance_identity_read"]["row_hash_newline_variants_observed"] is True,
        "Public personal reading or startup extent differs",
    )
    controls = [
        owner["preparation"]["startup_receipt"],
        owner["preparation"]["terminal_receipt"],
        owner["source321_registration"]["receipt"],
        owner["separate_old3422831_registry_note"]["receipt"],
        owner["independent_operator_correspondence"]["receipt"],
        failed["admission01_receipt"],
        failed["selected_successor_admission_receipt"],
        case["eligibility_reservation_and_readiness"]["receipt"],
        case["selected_admission02"]["receipt"],
        start["receipt"],
        source["receipt"],
        runtime["receipt"],
        root["receipt"],
    ]
    index = {r["path"]: r for r in owner["source_receipts"]}
    require(
        len(index) == len(owner["source_receipts"]) == 12
        and len({r["path"] for r in controls}) == 11
        and all(index.get(r["path"]) == r for r in controls),
        "Public receipt correspondence differs",
    )
    clock = dict(
        ordinal=case["identity"]["ordinal"],
        native_started=clocks["native_started_utc"],
        native_completed=clocks["actual_native_task_complete_utc"],
        outer_exit=0,
        observed_outer=clocks["outer_exit_observed_utc"],
        exact_outer_finish="UNKNOWN",
        root_accepted=root["accepted_utc"],
        source_sha256=source["receipt"]["sha256"],
        runtime_sha256=runtime["receipt"]["sha256"],
        root_sha256=root["receipt"]["sha256"],
    )
    return case["identity"], source, clock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "owner-return"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    out = args.root / "task107-census-241-20261211"
    prior = args.root / "task106-census-240-20261211/handoff"
    nomination = args.root / "cleenwerck-field-6779076-20261211"
    public = pinned(args.owner_return, FINAL)
    identity, source, clocks = check_final(json.loads(public))
    physical = pinned(out / "physical-pilot.json", PILOT)
    require(
        physical == pinned(nomination / "operator/PREFLIGHT.json", PILOT),
        "Physical pilot replay differs",
    )
    (row,) = json.loads(physical)["rows"]
    require(
        identity == {k: row[k] for k in IDENTITY}
        and row["ordinal"] == 6779076
        and row["eligible"] is True
        and all(
            row[k] is False for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Physical eligibility or identity differs",
    )
    release = pinned(
        nomination / "neutral-6779076/RELEASE.tsv", source["input_sha256"]["RELEASE.tsv"]
    )
    header, raw = release.splitlines(keepends=True)
    fields = dict(
        zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True)
    )
    require(
        len(fields) == source["full_original_release_fields"] == 30
        and sha(raw) == row["row_sha256"]
        and fields[b"primary_knowledge_source"] == b"infores:bacdive",
        "Physical source or row differs",
    )
    exact = pinned(prior / "exact-731.tsv", EXACT)
    authored = pinned(prior / "authored-240.tsv", AUTHORED)
    new_exact, new_authored = (
        insert_original(exact, row, 731, b"authored"),
        insert_original(authored, row, 240),
    )
    check_authored_projection(new_exact, new_authored)
    for old, new in ((exact, new_exact), (authored, new_authored)):
        require(
            b"".join(
                line for line in new.splitlines(keepends=True) if not line.startswith(b"6779076\t")
            )
            == old,
            "Predecessor changed beyond the single added identity",
        )
    added = "\t".join([str(row[k]) for k in IDENTITY] + ["infores:bacdive"]) + "\n"
    times = "\t".join(clocks) + "\n" + "\t".join(map(str, clocks.values())) + "\n"
    save_packet(
        out,
        {
            "physical-pilot.json": physical,
            "predecessor/exact-731.tsv": exact,
            "predecessor/authored-240.tsv": authored,
            "handoff/PUBLIC-TASK107-RETURN.json": public,
            "release-6779076.tsv": raw,
            "handoff/added-one.tsv": added.encode(),
            "handoff/exact-732.tsv": new_exact,
            "handoff/authored-241.tsv": new_authored,
            "handoff/public-source-runtime.tsv": times.encode(),
            "handoff/READBACK.md": Path(__file__).with_suffix(".md").read_bytes(),
        },
    )


if __name__ == "__main__":
    main()
