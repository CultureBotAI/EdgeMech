"""Enroll Task110's one public ordinary completion in the September census, 2026-12-11.

Use the physical-reader command in extend_task104_physical_census_20261211.py
at the top of the file. Keep its reader checkout db889e01609b1dcccbe3cc324b30895d415eec50,
campaign root, release and comparison. Set the ordinal to 5847544 and the output
directory to task110-census-242-20261211 for the new physical-pilot.json. Run
this adapter with --root and --owner-return pointing to the Task110 public JSON.
This adapter reopens that pilot, the private case's original physical inputs,
the Task107 ledgers and the local public owner return. It seals a private packet.
"""

import argparse
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from extend_task105_physical_census_20261211 import save_packet
from nonblind_six_axis_coverage_20261209 import pinned, require
from review_coverage_by_source_20261211 import IDENTITY

FINAL = "21fc2f3ef1892f396c7be3d77800464c477a4b8901edf1f77d5c401be63025e4"
PILOT = "1d17808c69866570d0ed6ee0575470f0b4c5703e5ca727f2a524dff4164fa1e2"
EXACT = "d28bf60b3a5923617b272a5b64c47eb8ef0805ff14763c8e0a9c05d3e6c328ef"
AUTHORED = "cd763d8e2aa53596c5a657285c1eaf4d3e19bdb9cf55ec8752e5bdde7dde5b4c"
HEADER = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"


def accepted_case(public):
    case = public["case"]
    require(
        public["visibility"] == case["visibility"] == "PUBLIC_STATUS_ONLY"
        and public["task"] == case["task"] == 110
        and case["disposition"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_BOUNDED_INDEPENDENT_READBACK"
        and case["independent_source_disposition"]
        == "PASS_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE_WITH_RETAINED_READBACK_LIMIT"
        and case["independent_runtime_disposition"]
        == "PASS_BOUNDED_ACTUAL_RUNTIME_TERMINAL_AND_ARTIFACT_LINKAGE_WITH_RETAINED_READBACK_LIMIT"
        and case["completed_ordinary_originals_this_intake"] == 1
        and (case["six_saved_categories_verified"], case["required_nonempty_details_verified"])
        == (6, 19)
        and (case["input_count"], case["control_count"], case["outer_exit_code"]) == (16, 3, 0)
        and not any(case["credits_added"].values()),
        "Public acceptance, independent checks, or credit differs",
    )
    metadata = public["source321_registration"]
    receipts = [
        *case["public_reviews"].values(),
        public["root_acceptance_receipt"],
        metadata["registration_receipt"],
        metadata["same_owner_readback_receipt"],
    ]
    require(
        metadata["new_assessments"] == 0
        and len({entry["path"] for entry in receipts}) == len(receipts) == 9
        and sorted(receipts, key=lambda r: r["path"])
        == sorted(public["source_receipts"], key=lambda r: r["path"]),
        "Public receipt index or separate registration differs",
    )
    return case


def enroll(root, owner_return):
    out = root / "task110-census-242-20261211"
    prior = root / "task107-census-241-20261211/handoff"
    saved = root / "wiegand-pla175-deposit-5847544-20261211"
    public_data = pinned(owner_return, FINAL)
    owner = json.loads(public_data)
    case = accepted_case(owner)
    pilot = pinned(out / "physical-pilot.json", PILOT)
    require(pilot == pinned(saved / "operator/physical-membership.json", PILOT), "Pilot differs")
    (row,) = json.loads(pilot)["rows"]
    require(
        {key: row[key] for key in IDENTITY} == case["identity"]
        and row["ordinal"] == 5847544
        and row["eligible"] is True
        and all(
            row[k] is False for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Public identity or physical eligibility differs",
    )
    raw = pinned(saved / "neutral/release-row.tsv", row["row_sha256"])
    header = pinned(saved / "neutral/release-header.tsv", HEADER)
    fields = dict(
        zip(header.rstrip(b"\n").split(b"\t"), raw.rstrip(b"\n").split(b"\t"), strict=True)
    )
    require(
        len(fields) == 30 and fields[b"primary_knowledge_source"] == b"infores:bacdive",
        "Physical source differs",
    )
    old_exact = pinned(prior / "exact-732.tsv", EXACT)
    old_authored = pinned(prior / "authored-241.tsv", AUTHORED)
    exact = insert_original(old_exact, row, 732, b"authored")
    authored = insert_original(old_authored, row, 241)
    check_authored_projection(exact, authored)
    for old, new in ((old_exact, exact), (old_authored, authored)):
        require(
            b"".join(
                line for line in new.splitlines(keepends=True) if not line.startswith(b"5847544\t")
            )
            == old,
            "Predecessor changed",
        )
    added = "\t".join([str(row[k]) for k in IDENTITY] + ["infores:bacdive"]) + "\n"
    detail = {
        key: case[key]
        for key in (
            "identity",
            "accepted_utc",
            "milestones",
            "outer_exit_code",
            "independent_source_disposition",
            "independent_runtime_disposition",
            "six_saved_categories_verified",
            "required_nonempty_details_verified",
            "input_count",
            "control_count",
            "source_extent_by_reader",
            "source_roles",
            "source_limits",
            "runtime_readback_limits",
            "public_reviews",
            "credits_added",
        )
    }
    detail["root_acceptance_receipt"] = owner["root_acceptance_receipt"]
    save_packet(
        out,
        {
            "physical-pilot.json": pilot,
            "release-5847544.tsv": raw,
            "predecessor/exact-732.tsv": old_exact,
            "predecessor/authored-241.tsv": old_authored,
            "handoff/PUBLIC-TASK110-RETURN.json": public_data,
            "handoff/added-one.tsv": added.encode(),
            "handoff/exact-733.tsv": exact,
            "handoff/authored-242.tsv": authored,
            "handoff/public-source-runtime.json": (json.dumps(detail, indent=2) + "\n").encode(),
            "handoff/READBACK.md": Path(__file__).with_suffix(".md").read_bytes(),
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--owner-return", type=Path, required=True)
    args = parser.parse_args()
    enroll(args.root, args.owner_return)
