"""Add the one independently accepted Rhea Task106 original to the 730/239 census.

First replay the single ordinal 14399241 with the same maintained September
physical reader/arguments as Task104, writing physical-pilot.json to the dated
private task106-census-240-20261211 directory. Inputs and outputs are local, Dec 11, 2026.
"""

import argparse
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, require, sha
from review_coverage_by_source_20261211 import IDENTITY

OWNER = "939be0d39e712502ffc286c95572866c68e55e0e144c738e89759f92baaf703f"
PHYSICAL = "ff2978fa644e8bc084612102a9bf7584d7a1fe0349724fd0bdb8603faf7e4667"
EARLY = "5b6d8979d8d9882e1cddfc3b10e4db3ba215aefec87c3c7a52ab822d0deed1e6"
EXACT = "da3481381bef35fe46a95a293ea4e8498af6b428bcf73ef8c08148d67b8fb3d7"
AUTHORED = "ffd7d191bd9cbc777abe022555cffe3022d866eb28eaf3dd0377fdc9ec42a85e"


def check_public(owner, case):
    src, runtime, root = (
        case["source_artifact_final"],
        case["runtime_final"],
        case["root_acceptance"],
    )
    admission, start = case["preparation_and_admission"], case["actual_startup"]
    prep = owner["preparation"]
    nested = [
        prep["startup_receipt"],
        prep["terminal_receipt"],
        admission["packet_receipt"],
        start["receipt"],
        src["receipt"],
        runtime["receipt"],
        root["receipt"],
    ]
    for group in (
        "source_registration",
        "dated_overlap_registration",
        "additive_old7603_operator_note",
        "independent_operator_correspondence",
    ):
        nested.append(owner[group]["receipt"])
    indexed = {r["path"]: r for r in owner["source_receipts"]}
    require(
        len(indexed) == len(owner["source_receipts"]) == 14
        and len({r["path"] for r in nested}) == len(nested) == 11
        and all(indexed[r["path"]] == r for r in nested),
        "Public receipt index differs",
    )
    status = "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
    personal = src["actual_source_extent"]
    require(
        personal["article_abstracts_read"]
        == personal["article_bodies_read"]
        == personal["article_images_tables_or_figures_read"]
        == 0
        and runtime["structural_readback"]["terminal_turn_completed_present"] is True,
        "Public personal article counts or native terminal differ",
    )
    require(
        owner["task"] == 106
        and owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["counts"]["ordinary_unique_originals_completed_and_accepted"]
        == root["ordinary_unique_originals_accepted"]
        == 1
        and root["disposition"] == case["state"] == status
        and src["disposition"] == "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and runtime["disposition"]
        == "PASS_BOUNDED_ACTUAL_RUNTIME_TERMINAL_AND_SAVED_OUTPUT_LINKAGE"
        and start["input_count"]
        == admission["positive_file_count"]
        == runtime["input_integrity"]["inputs"]
        == len(src["input_sha256"])
        == src["whole_original_tool_delivery_files"]
        == 19
        and runtime["input_integrity"]["controls"] == 3
        and len(runtime["output_pins"]) == 9
        and src["category_count_verified"] == runtime["structural_readback"]["axes"] == 6
        and src["required_nonempty_detail_count_verified"]
        == runtime["structural_readback"]["nonempty_axis_specific_details"]
        == 19
        and runtime["outer_exit_code"] == 0
        and runtime["exact_outer_exit_utc"] is None
        and not owner["additive_old7603_operator_note"]["case14399241_positive_input"],
        "Ordinary public scope or source/runtime evidence differs",
    )
    return dict(
        ordinal=case["identity"]["ordinal"],
        native_start_utc=start["native_started_utc"],
        native_finish_utc=runtime["native_completed_utc"],
        outer_exit=runtime["outer_exit_code"],
        root_outer_observed_utc=runtime["outer_observed_utc"],
        exact_outer_finish="UNKNOWN",
        accepted_utc=root["accepted_utc"],
        source_sha256=src["receipt"]["sha256"],
        runtime_sha256=runtime["receipt"]["sha256"],
        root_acceptance_sha256=root["receipt"]["sha256"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "owner-return"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    out = args.root / "task106-census-240-20261211"
    old = args.root / "task105-census-239-20261211/handoff"
    inputs = args.root / "rhea-directional-input-14399241-20261211"
    public = pinned(args.owner_return, OWNER)
    owner = json.loads(public)
    (case,) = owner["cases"]
    clock = check_public(owner, case)
    physical, early = (
        pinned(out / "physical-pilot.json", PHYSICAL),
        pinned(inputs / "operator/PHYSICAL-LOOKUP.json", EARLY),
    )
    (row,) = json.loads(physical)["rows"]
    historical = json.loads(early)
    require(
        case["identity"] == {k: row[k] for k in IDENTITY} == {k: historical[k] for k in IDENTITY}
        and row["ordinal"] == 14399241
        and row["eligible"] is True
        and all(
            row[k] is False for k in ("already_observed", "historical_overlap", "frozen_overlap")
        ),
        "Physical pilot or eligibility differs",
    )
    source = case["source_artifact_final"]
    release = pinned(inputs / "neutral-14399241/RELEASE.tsv", source["input_sha256"]["RELEASE.tsv"])
    header, raw = release.splitlines(keepends=True)
    columns = dict(
        zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True)
    )
    require(
        sha(raw) == row["row_sha256"]
        and len(columns) == source["full_original_release_fields"] == 30
        and columns[b"primary_knowledge_source"] == b"infores:rhea",
        "Release row bytes differ",
    )
    exact, authored = (
        pinned(old / "exact-730.tsv", EXACT),
        pinned(old / "authored-239.tsv", AUTHORED),
    )
    new_exact = insert_original(exact, row, 730, b"authored")
    new_authored = insert_original(authored, row, 239)
    check_authored_projection(new_exact, new_authored)
    for before, after in ((exact, new_exact), (authored, new_authored)):
        require(
            b"".join(r for r in after.splitlines(keepends=True) if not r.startswith(b"14399241\t"))
            == before,
            "Predecessor bytes differ after removing the new row",
        )
    added = "\t".join([str(row[k]) for k in IDENTITY] + ["infores:rhea"]) + "\n"
    clocks = "\t".join(clock) + "\n" + "\t".join(map(str, clock.values())) + "\n"
    files = {
        "physical-pilot.json": physical,
        "historical-physical-pilot.json": early,
        "release-14399241.tsv": raw,
        "predecessor/exact-730.tsv": exact,
        "predecessor/authored-239.tsv": authored,
        "handoff/PUBLIC-TASK106-RETURN.json": public,
        "handoff/added-one.tsv": added.encode(),
        "handoff/exact-731.tsv": new_exact,
        "handoff/authored-240.tsv": new_authored,
        "handoff/public-source-runtime.tsv": clocks.encode(),
        "handoff/READBACK.md": Path(__file__).with_suffix(".md").read_bytes(),
    }
    save_packet(out, files)


if __name__ == "__main__":
    main()
