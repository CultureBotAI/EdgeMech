"""Enroll the sole Task111 ordinary return against the frozen September release, 2026-12-11.

First run the documented physical reader at db889e01609b1dcccbe3cc324b30895d415eec50
as in extend_task104_physical_census_20261211.py, with --ordinal 6041298 and
--out EVIDENCE/task111-census-243-20261211/physical-pilot.json. Reopen it before
running this adapter. Supply the same dated --root and the original --owner-return.
Place the enrolled private operator note at workflow/operator-readback-template.md in
the output directory. Its expected SHA is READBACK. It is also preserved verbatim as
handoff/READBACK.md in the sealed packet for future offline reproductions.
"""

import argparse
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from extend_task110_physical_census_20261211 import HEADER
from nonblind_six_axis_coverage_20261209 import pinned, require
from review_coverage_by_source_20261211 import IDENTITY

ORDINAL = 6041298
FINAL = "5b12a89d54112b5e96add867fcc87a04e8433837e21d62f089890cba330a4725"
PILOT = "c5a854b482f22ed18608c4f9ff2961607421e6e1f97608dfe7b1fcc6989d6954"
EXACT = "8010e943a07cd183ac2180da760eb87553f5cb9f92edc719e8ce2cb87a757d31"
AUTHORED = "29139dfdee89b9b4637e23c5361b03670c8a8338eb3823e159d8d778219ee9ee"
READBACK = "06f05c775fe0cd24b878e13b6f34ef8fbc861d0226a8e64f0461c33fc7a88ff5"


def accepted_case(owner):
    case = owner["case"]
    require(
        owner["visibility"] == case["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["task"] == case["task"] == 111
        and case["identity"]["ordinal"] == ORDINAL
        and case["disposition"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_BOUNDED_INDEPENDENT_READBACK"
        and case["independent_source_disposition"] == "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and case["independent_runtime_disposition"]
        == "PASS_ACTUAL_NATIVE_TERMINAL_RUNTIME_AND_SAVED_ARTIFACT_LINKAGE_WITH_RETAINED_LIMITS"
        and case["completed_ordinary_originals_this_intake"] == 1
        and (case["six_saved_categories_verified"], case["required_nonempty_details_verified"])
        == (6, 19)
        and (case["input_count"], case["control_count"], case["outer_result"]["exit_code"])
        == (20, 3, 0)
        and not any(case["credits_added"].values()),
        "Incomplete public ordinary acceptance",
    )
    registration = owner["scheduling224_registration"]
    receipts = [
        *case["public_reviews"].values(),
        owner["root_acceptance_receipt"],
        registration["registration_receipt"],
        registration["same_owner_readback_receipt"],
    ]
    require(
        not any(registration["increments"].values())
        and len({r["path"] for r in receipts}) == len(receipts) == 9
        and sorted(receipts, key=lambda r: r["path"])
        == sorted(owner["source_receipts"], key=lambda r: r["path"]),
        "Scheduling count or public receipt index differs",
    )
    return case


def enroll(root, owner_return):
    out = root / "task111-census-243-20261211"
    prior = root / "task110-census-242-20261211/handoff"
    saved = root / "fervidobacterium-cell-shape-6041298-20261211"
    source = pinned(owner_return, FINAL)
    owner = json.loads(source)
    case = accepted_case(owner)
    pilot = pinned(out / "physical-pilot.json", PILOT)
    require(pilot == pinned(saved / "operator/PILOT.json", PILOT), "Earlier physical pilot differs")
    (row,) = json.loads(pilot)["rows"]
    require(
        {k: row[k] for k in IDENTITY} == case["identity"]
        and row["eligible"] is True
        and all(
            row[k] is False for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Physical identity or eligibility differs",
    )
    raw = pinned(saved / "neutral/RELEASE-ROW.tsv", row["row_sha256"])
    header = pinned(saved / "neutral/RELEASE-HEADER.tsv", HEADER)
    fields = dict(
        zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True)
    )
    require(
        len(fields) == 30 and fields[b"primary_knowledge_source"] == b"infores:bacdive",
        "Physical source differs",
    )
    old_exact = pinned(prior / "exact-733.tsv", EXACT)
    old_authored = pinned(prior / "authored-242.tsv", AUTHORED)
    exact = insert_original(old_exact, row, 733, b"authored")
    authored = insert_original(old_authored, row, 242)
    check_authored_projection(exact, authored)
    prefix = f"{ORDINAL}\t".encode()
    for old, new in ((old_exact, exact), (old_authored, authored)):
        require(
            b"".join(line for line in new.splitlines(keepends=True) if not line.startswith(prefix))
            == old,
            "Predecessor differs",
        )
    added = "\t".join([str(row[k]) for k in IDENTITY] + ["infores:bacdive"]) + "\n"
    detail = {
        k: case[k]
        for k in (
            "identity",
            "accepted_utc",
            "milestones",
            "outer_result",
            "independent_source_disposition",
            "independent_runtime_disposition",
            "six_saved_categories_verified",
            "required_nonempty_details_verified",
            "input_count",
            "control_count",
            "source_extent_by_reader",
            "endpoint_representation_limit",
            "source_roles",
            "source_limits",
            "runtime_readback_limits",
            "root_finite_reopen",
            "screen",
            "public_reviews",
            "credits_added",
        )
    }
    detail["root_acceptance_receipt"] = owner["root_acceptance_receipt"]
    save_packet(
        out,
        {
            "physical-pilot.json": pilot,
            "release-6041298.tsv": raw,
            "predecessor/exact-733.tsv": old_exact,
            "predecessor/authored-242.tsv": old_authored,
            "handoff/PUBLIC-TASK111-RETURN.json": source,
            "handoff/added-one.tsv": added.encode(),
            "handoff/exact-734.tsv": exact,
            "handoff/authored-243.tsv": authored,
            "handoff/public-source-runtime.json": (json.dumps(detail, indent=2) + "\n").encode(),
            "handoff/READBACK.md": pinned(out / "workflow/operator-readback-template.md", READBACK),
        },
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--owner-return", type=Path, required=True)
    args = cli.parse_args()
    enroll(args.root, args.owner_return)
