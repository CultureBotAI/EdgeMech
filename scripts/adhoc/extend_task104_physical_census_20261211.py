r"""Join the Task104 public return to the two Task103 physical census tables, 2026-12-11.

Reopen the independently produced single-ordinal release check and source pilot.
Write the one-row successor, predecessors, public provenance and relative digests
to the private dated census directory. This is ordinary review accounting.

Replay from this checkout with the project interpreter and its locked dependencies.
Use absolute paths: EVIDENCE for the dated private evidence root, RELEASE for
the September release directory, RETURN_FILE for the original Task104 owner JSON,
and READER for a separate EdgeMech checkout at db889e01609b1dcccbe3cc324b30895d415eec50.
That revision supplies check_pending_native_original_ids_20261210.py and its imports.
The reader requires a private output directory and a new output filename.

    umask 077
    out="$EVIDENCE/task104-census-237-20261211"
    mkdir -p -m 700 "$out"
    "$PYTHON" -B "$READER/scripts/adhoc/check_pending_native_original_ids_20261210.py" \
        --root "$EVIDENCE" --release "$RELEASE" \
        --comparison "$EVIDENCE/native-local-task52-check-20261210/compare-task52-three-706.json" \
        --comparison-sha256 0866717e31c954b95cade1b53c56ff9c3784d3c3204ee67ca9b73715f7bcbcb4 \
        --ordinal 3422831 --out "$out/physical-pilot.json"
    "$PYTHON" -B scripts/adhoc/extend_task104_physical_census_20261211.py \
        --root "$EVIDENCE" --owner-return "$RETURN_FILE"

PYTHON denotes the environment prepared by the repository's frozen uv sync.
For an existing result, write the physical replay to a fresh private directory
and compare it to physical-pilot.json before rerunning the idempotent join.
"""

import argparse
import json
from operator import itemgetter
from pathlib import Path

from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY

ORDINAL = 3422831
RETURN = "18826db1e5626ccc9a113610070e9bbda12d6ebb785e34a48df1c02b36477e0a"
PILOT = "6f982b294325e0fe7f7814605922f6a5826d86c33069a64cfb9125b048854471"
PHYSICAL = "10de92b230bf4d6f9df5ee5b024356392efa90e0e983808ba2aa319745d782f9"
EXACT = "f0417cc74a085f2fd5054f03c808cb6c90a35d2dc89d12a4c6b80a27d240e353"
AUTHORED = "7643dc6d4236e5c3cbd7223023abdd415ef3fd279aaa019f56df70cde09c0f2e"


def check_public(owner):
    case = owner["case"]
    checks = [
        case[name]
        for name in (
            "independent_runtime_terminal",
            "independent_source_artifact_final",
            "independent_startup",
            "packet",
            "preparation",
            "root_final_acceptance",
        )
    ] + [
        owner[name]
        for name in (
            "old2918065_additive_note",
            "operator_independent_readback",
            "operator_overlap_registration",
            "operator_source_registration",
        )
    ]
    receipts = [item["receipt"] for item in checks]
    require(len({item["path"] for item in receipts}) == 10, "Repeated public receipt")
    by_path = itemgetter("path")
    require(
        sorted(receipts, key=by_path) == sorted(owner["source_receipts"], key=by_path),
        "Public receipt path, size or digest differs",
    )
    source = case["independent_source_artifact_final"]
    runtime = case["independent_runtime_terminal"]
    root = case["root_final_acceptance"]
    structure = source["verification"]
    require(
        owner["task"] == 104
        and owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["counts"]["ordinary_unique_originals_completed_and_accepted"] == 1
        and owner["counts"]["additive_old_case_assessments"] == 0
        and source["disposition"] == "COMPLETED_WITH_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and runtime["disposition"] == "PASS_BOUNDED_RUNTIME_TERMINAL_AND_ARTIFACT_CORRESPONDENCE"
        and root["disposition"]
        == case["state"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
        and source["reading_depth"] == case["actual_personal_source_extent"]
        and structure["categorical_axes"] == runtime["completed_axes"] == 6
        and structure["required_details"] == runtime["populated_required_details"] == 19
        and structure["positive_inputs"] == runtime["positive_input_count"] == 22
        and structure["controls"] == 3
        and len(runtime["output_pins"]) == 9
        and runtime["clock"]["outer_exit_code"] == 0,
        "Incomplete ordinary source or runtime evidence",
    )
    return case["identity"]


def insert_original(previous, identity, count, role=None):
    """Insert one ordered TSV line; retain the original line endings and bytes."""
    lines = previous.splitlines(keepends=True)
    fields = [line.rstrip(b"\n").split(b"\t") for line in lines]
    require(len(lines) == count and all(line.endswith(b"\n") for line in lines), "Wrong ledger")
    numbers = [int(row[0]) for row in fields]
    require(numbers == sorted(numbers), "Unsorted predecessor")
    parts = [str(identity[key]).encode() for key in IDENTITY]
    for i, value in enumerate(parts):
        column = {row[i] for row in fields}
        require(len(column) == count and value not in column, "Repeated physical identity")
    added = b"\t".join(parts + ([role] if role else [])) + b"\n"
    pos = sum(ordinal < identity["ordinal"] for ordinal in numbers)
    return b"".join(lines[:pos] + [added] + lines[pos:])


def check_authored_projection(exact, authored):
    projection = b"".join(
        line.rsplit(b"\t", 1)[0] + b"\n"
        for line in exact.splitlines(keepends=True)
        if line.endswith((b"\tauthored\n", b"\tauthored_and_historical\n"))
    )
    require(authored == projection, "Authored ledger differs from full census")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True, help="Dated private evidence root")
    cli.add_argument("--owner-return", type=Path, required=True)
    args = cli.parse_args()
    out = args.root / "task104-census-237-20261211"
    old = args.root / "task103-census-236-20261211" / "handoff"
    genus = args.root / "bacdive-inferred-genus-sources-20261211"
    public = pinned(args.owner_return, RETURN)
    owner = json.loads(public)
    identity = check_public(owner)
    pilot = pinned(genus / "pilot-3422831.json", PILOT)
    physical = pinned(out / "physical-pilot.json", PHYSICAL)
    (row,) = json.loads(physical)["rows"]
    for document in (json.loads(pilot), row):
        require(identity == {key: document[key] for key in IDENTITY}, "Physical identity differs")
    require(
        identity["ordinal"] == ORDINAL
        and row["eligible"] is True
        and all(
            row[key] is False
            for key in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Physical scope differs",
    )
    raw = pinned(genus / "neutral-3422831/release-row.tsv", row["row_sha256"])
    primary = raw.split(b"\t")[4]
    require(primary == b"infores:bacdive", "Released primary source differs")
    previous_exact = pinned(old / "exact-727.tsv", EXACT)
    previous_authored = pinned(old / "authored-236.tsv", AUTHORED)
    exact = insert_original(previous_exact, identity, 727, b"authored")
    authored = insert_original(previous_authored, identity, 236)
    check_authored_projection(exact, authored)
    case = owner["case"]
    runtime = case["independent_runtime_terminal"]
    clock = runtime["clock"]
    interval = clock["outer_observation_interval_utc"]
    source = case["independent_source_artifact_final"]
    root = case["root_final_acceptance"]
    values = dict(
        ordinal=ORDINAL,
        native_start_utc=clock["native_started_utc"],
        native_finish_utc=clock["native_complete_utc"],
        outer_exit=clock["outer_exit_code"],
        outer_start_inclusive=interval["inclusive_start"],
        outer_end_exclusive=interval["exclusive_end"],
        exact_outer_finish=clock["outer_exact_process_finish_utc"],
        accepted_utc=root["accepted_utc"],
        source_sha256=source["receipt"]["sha256"],
        runtime_sha256=runtime["receipt"]["sha256"],
        root_acceptance_sha256=root["receipt"]["sha256"],
    )
    runtime_tsv = "\t".join(values) + "\n" + "\t".join(map(str, values.values())) + "\n"
    added = b"\t".join([str(identity[k]).encode() for k in IDENTITY] + [primary]) + b"\n"
    members = {
        "physical-pilot.json": physical,
        "source-pilot.json": pilot,
        "release-row.tsv": raw,
        "predecessor/exact-727.tsv": previous_exact,
        "predecessor/authored-236.tsv": previous_authored,
        "handoff/exact-728.tsv": exact,
        "handoff/authored-237.tsv": authored,
        "handoff/added-one.tsv": added,
        "handoff/PUBLIC-TASK104-RETURN.json": public,
        "handoff/public-source-runtime.tsv": runtime_tsv.encode(),
        "handoff/READBACK.md": (Path(__file__).with_suffix(".md")).read_bytes(),
    }
    for name, data in members.items():
        save_once(out / name, data)
        private_readback(out / name, data)
    manifest = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(members.items())).encode()
    save_once(out / "HANDOFF.sha256", manifest)
    private_readback(out / "HANDOFF.sha256", manifest)
    print(sha(manifest))


if __name__ == "__main__":
    main()
