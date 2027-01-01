"""Describe which relation judgments are comparable in a nonblind census, #508.

2026-12-09. Read a pinned census receipt, authored packets and the released
shape-model audit. Write a private per-original report and independent counts.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import append_nonblind_assessments_20261209 as append
import nonblind_six_axis_coverage_20261209 as core
import yaml

MODEL_SHA = "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c"
REVIEWED = "a62251ce3cd096452c9eeee2b38b6c0650acf759dbddd6e954b7391374aae551"
PROJECT_EXAMPLE = "bf73a3838aa09279dc7c0131da9331f63ed07e2e9727df539a8b022948443a1a"
# These manual interpretations apply only to the exact source + pointer in the
# reviewed receipt. Unreviewed versions do not inherit a basis from an ordinal.
AUTHORED_BASES = {
    "strict_endpoint_signature": {
        7526,
        7608,
        649340,
        3065840,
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
    },
    "endpoint_signature_and_substrate_or_assay_context": {7504, 7505},
    "concept_mapping_or_taxonomic_relationship_in_context": {
        3076423,
        3076456,
        3076461,
        3076462,
        3076469,
        3076499,
        3076501,
        3076502,
        3076507,
        5985929,
        6780727,
        7681029,
        7682711,
        7682712,
        7682713,
        7702178,
        7750708,
        7750709,
        7750710,
        7773546,
        7779193,
        7779194,
        7779195,
        7961830,
        7961831,
        7961832,
        16788016,
        16880055,
    },
    "taxonomic_class_interpretation_unresolved": {3379441, 14593921},
    # The authored relation pointer has only a category. An independently
    # observed model outcome cannot assign a basis to the author's category.
    "unknown": {3076460},
}


def relation_version(row):
    return next(v for v in reversed(row["versions"]) if v["axis_pointer"] != "/source_fidelity")


def source_relation(root, row, filament):
    version = relation_version(row)
    name = version["source"]
    published = name == "published filament assessment"
    data = core.pinned(filament if published else root / name, version["sha256"])
    document = yaml.safe_load(data) if published else json.loads(data)
    axes = core.at_pointer(document, version["axis_pointer"])
    if isinstance(axes, list):
        [(index, value)] = [(i, v) for i, v in enumerate(axes) if v["axis"] == "relation"]
        token = str(index)
    else:
        value, token = axes["relation"], "relation"
    recorded = value
    if isinstance(value, dict):
        recorded = value["category"]
    elif isinstance(value, list):
        recorded = value[0]
    core.require(
        recorded == row["versions"][-1]["categories"]["relation"], "Authored category differs"
    )
    source = {
        "file": name,
        "sha256": version["sha256"],
        "pointer": version["axis_pointer"] + "/" + token,
    }
    return source, value, recorded


def ledger_rows(anchored, stream):
    core.require(
        stream["format"] == "edgemech-nonblind-append-readback/v1"
        and stream["input_sha256"]["frozen_45"] == append.ANCHOR_SHA,
        "Wrong ledger or anchor",
    )
    cases = dict(anchored)
    updates = stream["rows"]
    core.require(len(updates) == len({r["ordinal"] for r in updates}), "Duplicate ledger update")
    for row in updates:
        n = row["ordinal"]
        if n in cases:
            core.require(
                all(cases[n][k] == row[k] for k in ("occurrence_id", "row_sha256")),
                "Different original for anchored ordinal",
            )
        cases[n] = row
    core.require(
        len(cases)
        == len({r["occurrence_id"] for r in cases.values()})
        == stream["summary"]["distinct_six_axis"],
        "Wrong census population",
    )
    return cases


def primary_basis(row, reference):
    if reference:
        ver, prior = relation_version(row), relation_version(reference)
        if all(ver[k] == prior[k] for k in ("source", "sha256", "axis_pointer")):
            matches = [
                name for name, numbers in AUTHORED_BASES.items() if row["ordinal"] in numbers
            ]
            core.require(len(matches) == 1, "Expected one registered basis")
            return matches[0]
    ver = relation_version(row)
    if (
        row["ordinal"] == 4442647
        and ver["sha256"] == PROJECT_EXAMPLE
        and ver["axis_pointer"] == "/axes"
    ):
        return "documented_project_convention"
    return "unknown"


def model_result(check, identifier, row_sha=None):
    if check is None:
        return {"strict_domain": "unknown", "strict_range": "unknown", "project_result": "unknown"}
    core.require(
        check["occurrence_id"] == identifier
        and (row_sha is None or check["row_sha256"] == row_sha),
        "Model and census refer to different original rows",
    )
    return {
        "strict_domain": check["strict_domain"],
        "strict_range": check["strict_range"],
        "project_result": check["project_outcome"],
    }


def summarize(rows):
    by_basis = defaultdict(Counter)
    model = Counter()
    for row in rows:
        by_basis[row["reported_primary_basis"]][row["reported_primary_category"]] += 1
        model[row["strict_domain"], row["strict_range"], row["project_result"]] += 1
    return {
        "reported_primary_categories": Counter(r["reported_primary_category"] for r in rows),
        "reported_categories_by_basis": dict(by_basis),
        "independent_shape_checker": [
            {"strict_domain": d, "strict_range": r, "project_result": p, "originals": n}
            for (d, r, p), n in sorted(model.items())
        ],
    }


def run(args):
    stream = json.loads(core.pinned(args.ledger, args.ledger_sha256))
    anchored = append.anchor_rows(args.root)
    cases = ledger_rows(anchored, stream)
    baseline = args.root / "nonblind-assessment-coverage-20261209/append-full-505.json"
    reviewed = ledger_rows(anchored, json.loads(core.pinned(baseline, REVIEWED)))
    if args.ordinal is not None:
        cases = {args.ordinal: cases[args.ordinal]}
    model = json.loads(core.pinned(args.root / "shape-model-cohort/final/full.json", MODEL_SHA))
    wanted = set(cases)
    if args.comparison:
        wanted.add(4442647)
    selected = [r for r in model["rows"] if r["ordinal"] in wanted]
    checks = {r["ordinal"]: r for r in selected}
    core.require(len(checks) == len(selected), "Duplicate model original")
    rows = []
    for n, row in sorted(cases.items()):
        source, value, category = source_relation(args.root, row, args.filament_packet)
        rows.append(
            {
                "ordinal": n,
                "occurrence_id": row["occurrence_id"],
                "row_sha256": row["row_sha256"],
                "source": source,
                "authored_relation": value,
                "reported_primary_category": category,
                "reported_primary_basis": primary_basis(row, reviewed.get(n)),
                **model_result(checks.get(n), row["occurrence_id"], row["row_sha256"]),
            }
        )
    result = {
        "format": "edgemech-nonblind-relation-basis/v1",
        "ledger_sha256": args.ledger_sha256,
        "reviewed_sources_ledger_sha256": REVIEWED,
        "model_sha256": MODEL_SHA,
        "rows": rows,
        "summary": summarize(rows),
        "new_formal_scientific_credit": 0,
        "new_calibration_credit": 0,
        "new_production_credit": 0,
    }
    if args.comparison:
        control = json.loads(core.pinned(args.comparison, PROJECT_EXAMPLE))
        n = control["ordinal"]
        core.require(n == 4442647 and n in checks, "Missing project comparison original")
        result["separate_comparison"] = {
            "ordinal": n,
            "occurrence_id": control["occurrence_id"],
            "source_sha256": PROJECT_EXAMPLE,
            "pointer": "/axes/relation",
            "reported_primary_category": control["axes"]["relation"]["category"],
            "reported_primary_basis": "documented_project_convention",
            "adds_to_census": False,
            **model_result(checks[n], control["occurrence_id"]),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "ledger", "filament-packet", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--ledger-sha256", required=True)
    parser.add_argument("--ordinal", type=int)
    parser.add_argument("--comparison", type=Path)
    args = parser.parse_args()
    result = run(args)
    data = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    core.save_once(args.out, data)
    core.private_readback(args.out, data)
    print(json.dumps({"sha256": core.sha(data), "rows": len(result["rows"])}))


if __name__ == "__main__":
    main()
