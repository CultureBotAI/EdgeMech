"""Join the two accepted Task105 public originals to the 728/237 physical ledgers.

Inputs are the dated private evidence root and combined public return. Generate
physical-pilot.json for 7603 and reopen it before physical-two.json with both
7603 and 4442559. Use the physical reader, revision, comparison and September
release described in extend_task104_physical_census_20261211.py. December 11, 2026.
"""

import argparse
import json
from pathlib import Path

from extend_task104_physical_census_20261211 import check_authored_projection, insert_original
from nonblind_six_axis_coverage_20261209 import pinned, private_readback, require, sha
from prepare_bacdive_citation_20261208 import save_once
from review_coverage_by_source_20261211 import IDENTITY

OWNER = "02d334f2ad7cd3d86d415a722f5e063092f9c402cf4cc90847d5860e6da813c9"
ONE = "a3e28b0c2b2008df5fe9c4d98fe871db7a7543aae6043166a419ebdd29913dd4"
TWO = "d7cd0b9ea46af72e29f2d556de986d37950ef4c550347ddd594ac6fc3ab55b61"
EXACT = "009b3c53761a017b8e4754f6d35c6cc3e163db415d780203ff6536efd3ea27c8"
AUTHORED = "38f676dfced6e208acca0855aabe74390a8de485dad08ef7dc305f5484cf261f"


def check_receipts(owner):
    prep = owner["preparation"]
    registration = owner["source_registration"]
    nested = [
        prep["startup_receipt"],
        prep["terminal_receipt"],
        registration["receipt"],
        registration["independent_readback"]["receipt"],
    ]
    for case in owner["cases"]:
        nested.append(case["preparation"]["packet_receipt"])
        nested.extend(
            case[k]["receipt"]
            for k in ("startup", "runtime_final", "source_artifact_final", "root_acceptance")
        )
    index = {r["path"]: r for r in owner["source_receipts"]}
    require(
        len(index) == len(owner["source_receipts"]) == 16
        and len({r["path"] for r in nested}) == len(nested) == 14
        and all(r == index[r["path"]] for r in nested),
        "Public receipt index mismatch",
    )


def check_case(case, physical):
    identity = {k: physical[k] for k in IDENTITY}
    src, runtime, root = (
        case["source_artifact_final"],
        case["runtime_final"],
        case["root_acceptance"],
    )
    v = src["verification"]
    require(
        identity == case["identity"]
        and physical["eligible"] is True
        and all(
            physical[k] is False
            for k in ("already_observed", "historical_overlap", "frozen_overlap")
        ),
        "Public identity or physical eligibility mismatch",
    )
    require(
        root["ordinary_unique_originals_accepted"] == 1
        and root["disposition"]
        == case["state"]
        == "ACCEPTED_COMPLETED_ORDINARY_SIX_AXIS_ASSESSMENT_WITH_INDEPENDENT_READBACK"
        and src["status"] == "COMPLETED_WITH_BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE"
        and runtime["disposition"]
        == "PASS_BOUNDED_ACTUAL_RUNTIME_TERMINAL_INPUT_PRESERVATION_AND_SAVED_ARTIFACT_LINKAGE"
        and v["categorical_axes"] == runtime["axis_count"] == 6
        and v["required_details"] == runtime["detail_count"] == 19
        and v["positive_inputs"] == case["preparation"]["positive_input_count"]
        and v["controls"] == 3
        and len(runtime["output_pins"]) == 9
        and runtime["inputs_and_controls_preserved"] is True
        and runtime["outer_result"]["exit_code"] == 0
        and runtime["outer_result"]["exact_exit_utc"] is None,
        "Source or runtime extent differs",
    )
    return dict(
        ordinal=physical["ordinal"],
        native_start_utc=case["startup"]["native_started_utc"],
        native_finish_utc=runtime["native_completed_utc"],
        outer_exit=0,
        outer_start_inclusive=runtime["outer_result"]["observation_interval_start_inclusive"],
        outer_end_exclusive=runtime["outer_result"]["observation_interval_end_exclusive"],
        exact_outer_finish="UNKNOWN",
        accepted_utc=root["accepted_utc"],
        positive_inputs=v["positive_inputs"],
        source_sha256=src["receipt"]["sha256"],
        runtime_sha256=runtime["receipt"]["sha256"],
        root_acceptance_sha256=root["receipt"]["sha256"],
    )


def save_packet(out, files):
    for name, data in files.items():
        save_once(out / name, data)
        private_readback(out / name, data)
    manifest = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(files.items())).encode()
    save_once(out / "HANDOFF.sha256", manifest)
    private_readback(out / "HANDOFF.sha256", manifest)
    print(sha(manifest))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "owner-return"):
        cli.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    out = args.root / "task105-census-239-20261211"
    old = args.root / "task104-census-237-20261211/handoff"
    public = pinned(args.owner_return, OWNER)
    owner = json.loads(public)
    require(
        owner["task"] == 105
        and owner["visibility"] == "PUBLIC_STATUS_ONLY"
        and owner["counts"]["ordinary_unique_originals_completed_and_accepted"] == 2
        and owner["counts"]["operator_added_assessments"] == 0,
        "Wrong enrollment scope",
    )
    check_receipts(owner)
    one, two = pinned(out / "physical-pilot.json", ONE), pinned(out / "physical-two.json", TWO)
    rows = json.loads(two)["rows"]
    archived_pilot = json.loads(
        pinned(
            args.root / "bacdive-ec-input-16-20261211/operator/physical-7603.json",
            "bbef0c03c61e195f8eafcc9fad24d87e1480086878b6d2db536ba5a91ae04457",
        )
    )
    require(
        all(archived_pilot[key] == rows[0][key] for key in IDENTITY),
        "Earlier physical pilot identity differs",
    )
    require(
        json.loads(one)["rows"] == [rows[0]] and [r["ordinal"] for r in rows] == [7603, 4442559],
        "Saved single-ordinal pilot differs",
    )
    ec = pinned(
        args.root / "bacdive-ec-input-16-20261211/neutral-7603/RELEASE.tsv",
        "a9b26121b7e9e22aa7a470fecd1717865a9c85eb0272c78a197224b825637d16",
    ).splitlines(keepends=True)[1]
    jung = pinned(
        args.root / "jung-deposit-4442559-20261211/neutral/RELEASE.tsv", rows[1]["row_sha256"]
    )
    old_exact, old_authored = (
        pinned(old / "exact-728.tsv", EXACT),
        pinned(old / "authored-237.tsv", AUTHORED),
    )
    exact, authored = old_exact, old_authored
    added, clocks = [], []
    for i, (case, row, raw) in enumerate(zip(owner["cases"], rows, (ec, jung), strict=True)):
        clock = check_case(case, row)
        require(
            sha(raw) == row["row_sha256"] and raw.split(b"\t")[4] == b"infores:bacdive",
            "Release row bytes or primary source differ",
        )
        exact = insert_original(exact, row, 728 + i, b"authored")
        authored = insert_original(authored, row, 237 + i)
        added.append("\t".join([str(row[k]) for k in IDENTITY] + ["infores:bacdive"]))
        clocks.append(clock)
    check_authored_projection(exact, authored)
    for before, after in ((old_exact, exact), (old_authored, authored)):
        restored = b"".join(
            line
            for line in after.splitlines(keepends=True)
            if line.split(b"\t", 1)[0] not in {b"7603", b"4442559"}
        )
        require(restored == before, "Predecessor reconstruction differs")
    runtime_table = ["\t".join(clocks[0])] + ["\t".join(map(str, r.values())) for r in clocks]
    files = {
        "predecessor/exact-728.tsv": old_exact,
        "predecessor/authored-237.tsv": old_authored,
        "physical-pilot.json": one,
        "physical-two.json": two,
        "release-7603.tsv": ec,
        "release-4442559.tsv": jung,
        "handoff/PUBLIC-TASK105-RETURN.json": public,
        "handoff/exact-730.tsv": exact,
        "handoff/authored-239.tsv": authored,
        "handoff/added-two.tsv": ("\n".join(added) + "\n").encode(),
        "handoff/public-source-runtime.tsv": ("\n".join(runtime_table) + "\n").encode(),
        "handoff/READBACK.md": Path(__file__).with_suffix(".md").read_bytes(),
    }
    save_packet(out, files)


if __name__ == "__main__":
    main()
