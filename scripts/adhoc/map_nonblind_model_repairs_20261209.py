"""Map 47 authored relation/node decisions to existing source repairs and policy, 2026-12-09.

Read the frozen #494 ledger and repaired-claim inventory. Persist only the case
identities, reported semantic categories, existing repair references and counts.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import append_nonblind_assessments_20261209 as append
import nonblind_relation_basis_20261209 as basis
import nonblind_six_axis_coverage_20261209 as core

TRIAGE = "df0794d2744adccdfd51315c88060b6266cc6968916b87b22e770fa358b5aebf"
CLAIM_GROUPS = {
    "October same-source assembly relation verified; EdgeMech #435": {
        7681029,
        7682713,
        7702178,
        7750710,
        7773546,
        7779195,
        7961832,
        16788016,
        16880055,
    },
    "source numeric/GOLD candidate; KG #2118": {
        7682711,
        7682712,
        7750708,
        7750709,
        7779193,
        7779194,
        7961830,
        7961831,
    },
    "source wrong-strain candidate; KG #2078": {6780727},
    "source wrong-strain candidate; KG #2097": {5985929},
    "source substrate candidate; KG #2067": {7505},
    "merged producer correction; KG #1849; EdgeMech #485; release unverified": {649340},
}
SHAPES = {
    3065840,
    3076460,
    3225222,
    3341761,
    3442723,
    3451217,
    3470810,
    3470816,
    3474350,
    4381744,
    5991599,
    6611515,
}
ACTIVITIES = {7504, 7505, 7526, 7608}
DEPOSITS = {3076423, 3076456, 3076461, 3076462, 3076469, 3076499, 3076501, 3076502, 3076507}


def status(number, axes):
    repairs = [k for k, numbers in CLAIM_GROUPS.items() if number in numbers]
    core.require(
        len(repairs) == int(axes["claim"] == "CONTRADICTED_AS_STATED"),
        "Contradicted-claim inventory differs",
    )
    relation = repairs[0] if repairs else None
    if number in SHAPES or number == 649340:
        relation = "strict signature versus project convention; KG #643/#1000; EdgeMech #378"
    elif number in ACTIVITIES:
        relation = "induced input range; KG #2068"
        if number == 7504:
            relation += (
                "; the assertion omits kit, well and edition; competing manufacturer edition "
                "evidence remains unresolved under EdgeMech #416"
            )
        elif number == 7505:
            relation += (
                "; incorrect substrate is addressed by KG #2067; the unqualified assertion "
                "still omits the assay context, outside that target correction"
            )
    elif number in DEPOSITS:
        relation = "supported concept-level crosswalk; no modeled defect reported"
    elif number == 14593921:
        relation = "documented strain-to-NCBITaxon class convention; KG #834; strict interpretation unresolved"
    elif number == 3379441:
        relation = "LPSN target class interpretation unresolved; NCBITaxon convention KG #834 has narrower scope"
    core.require(relation is not None, "Unmapped relation")
    subject = {
        3379441: "wrong strain selected for this source; KG #2090; independent source preserved",
        5985929: "wrong strain selected for this source; KG #2097; independent source preserved",
        7773546: "display label lacks subspecies rank marker; KG #2098",
        16880055: "display label lacks subspecies rank marker; KG #2098",
    }
    for n in ACTIVITIES:
        subject[n] = "EC activity also typed as protein; KG #2068 and historical KG #437"
    object_ = {
        7505: "wrong substrate target; KG #2067",
        5985929: "display label lacks subspecies rank marker; KG #2098",
        649340: "generic class loses source specificity; KG #1849 and EdgeMech #485",
        3442723: "cell outline versus multicell arrangement unresolved; EdgeMech #399/#400/#408",
    }
    for name, mapping in (("subject_node", subject), ("object_node", object_)):
        core.require(
            (number in mapping) == (axes[name] != "CORRECT"), f"Unmapped or extra {name} finding"
        )
    return {
        "existing_claim_repair": repairs[0] if repairs else None,
        "relation": relation,
        "subject_node": subject.get(number),
        "object_node": object_.get(number),
    }


def check_claim_inventory(data):
    """Read only the explicit September ordinal column, excluding source-row annotations."""
    numbers = []
    for line in data.decode().splitlines():
        if line.startswith("|"):
            column = line.split("|")[2]
            column = re.sub(r"\([^)]*\)", "", column)
            numbers.extend(int(token) for token in re.findall(r"\b\d+\b", column))
    expected = [n for group in CLAIM_GROUPS.values() for n in group]
    core.require(
        len(numbers) == len(set(numbers)) == 21 and sorted(numbers) == sorted(expected),
        "Prior inventory and mapped original ordinals differ",
    )


def report(root, ordinal):
    directory = root / "nonblind-assessment-coverage-20261209"
    held = core.pinned(directory / "append-full-505.json", basis.REVIEWED)
    check_claim_inventory(
        core.pinned(directory / "contradicted-originals-repair-triage-20261209.md", TRIAGE)
    )
    cases = basis.ledger_rows(append.anchor_rows(root), json.loads(held))
    rows = []
    for n in [ordinal] if ordinal is not None else sorted(cases):
        row = cases[n]
        latest = row["versions"][-1]
        axes = latest["categories"]
        rows.append(
            {
                "ordinal": n,
                "occurrence_id": row["occurrence_id"],
                "row_sha256": row["row_sha256"],
                "categories": axes,
                "latest_decision_sha256": latest["sha256"],
                "model_and_repair": status(n, axes),
            }
        )
    supported = [r for r in rows if r["categories"]["claim"] == "SUPPORTED_AS_STATED"]
    return {
        "format": "edgemech-47-model-repair-map/v1",
        "ledger_sha256": basis.REVIEWED,
        "earlier_claim_inventory_sha256": TRIAGE,
        "rows": rows,
        "summary": {
            "originals": len(rows),
            "previously_mapped_contradicted_claims": sum(
                r["model_and_repair"]["existing_claim_repair"] is not None for r in rows
            ),
            "supported_claims_by_authored_relation": Counter(
                r["categories"]["relation"] for r in supported
            ),
            "authored_categories": {
                k: Counter(r["categories"][k] for r in rows)
                for k in ("relation", "subject_node", "object_node")
            },
            "new_scientific_credit": 0,
            "new_calibration_credit": 0,
            "new_production_credit": 0,
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--ordinal", type=int)
    args = cli.parse_args()
    result = report(args.root, args.ordinal)
    data = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    core.save_once(args.out, data)
    core.private_readback(args.out, data)
    print(json.dumps({"sha256": core.sha(data), "summary": result["summary"]}, sort_keys=True))


if __name__ == "__main__":
    main()
