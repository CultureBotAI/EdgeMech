"""Plan offline work searches for recurrent native PubMed citations (#321, 2026-12-11).

Use the retained registry screen, disjoint reservation lists, two NCBI response
archives and the native item crosswalk. Write private pilot and full JSON plans.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from plan_pubmed_pii_bibliographic_queries_20261211 import SOURCES as PII_SOURCES
from plan_pubmed_pii_bibliographic_queries_20261211 import measure
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

INPUTS = {
    **PII_SOURCES,
    "prior": ("retained-registry-unresolved-titles-20261211/handoff/full.json",
              "2a085f09357e3e62f60656694d47db9c68f000f8182e6ec242b56989056562ae"),
    "pmc_plan": ("pmc-front-matter-bibliography-20261211/full-plan.json",
                 "fed2df770a1be055c1a22d24050cd900b525243bec50e9153e06d230fe9cbc3d"),
    "pii_plan": ("crossref-pii-work-comparison-20261211/verified/query-plan-full.json",
                 "f36e36e3c9d9324b59b1a2e203ddfc90a32c9a9c68b45f123632a20684986021"),
}


def select(prior, pmc, pii):
    selected = {}
    occupied = set()
    for uid, evidence in prior.items():
        items = evidence["native_items"]
        if (uid in pmc or uid in pii or evidence["previous_openalex_candidate"] != ""
                or evidence["registry_leads"] != [] or len(items) < 2):
            continue
        require(len(items) == len(set(items)) and not occupied.intersection(items),
                "Repeated native item inside the selected population")
        selected[uid] = len(items)
        occupied.update(items)
    return selected


def make_report(inputs, uids, selected):
    rows = measure(inputs, uids, require_pii=False)
    for row in rows:
        uid = row["pmid"]
        require(len(row["native_items"]) == selected[uid], "Different native multiplicity")
        require(not any(v["type"] == "doi" for k in ("article_ids", "elocations")
                        for v in row["efetch"][k])
                and not any(v["idtype"] == "doi" for v in row["esummary"]["articleids"]),
                "Typed DOI in a primary NCBI field")
        require("@" not in json.dumps(row), "Contact-like string in bibliographic projection")
    return {
        "inputs": INPUTS, "works": len(rows), "native_items": sum(selected[uid] for uid in uids),
        "works_by_native_item_count": dict(sorted(Counter(selected[uid] for uid in uids).items())),
        "rows": rows, "scope": "Anonymous bibliographic request plan. No provider requests or DOI assignments.",
    }


def run(phase, root, out):
    inputs = {name: checked_file(root / rel, pin) for name, (rel, pin) in INPUTS.items()}
    pmc = set(json.loads(inputs["pmc_plan"])["by_pmid"])
    pii_rows = json.loads(inputs["pii_plan"])["rows"]
    pii = {row["pmid"] for row in pii_rows}
    require(len(pmc) == 80 and len(pii_rows) == len(pii) == 73, "Different reserved populations")
    selected = select(json.loads(inputs["prior"])["by_pmid"], pmc, pii)
    require(len(selected) == 127 and sum(selected.values()) == 311, "Unexpected recurrent cohort")
    # The unique most recurrent item group is the same control for both phases.
    maximum = max(selected.values())
    controls = {uid for uid, count in selected.items() if count == maximum}
    require(len(controls) == 1 and maximum == 6, "Ambiguous pilot")
    pilot = make_report(inputs, controls, selected)
    blob = encoded(pilot)
    path = out / "query-plan-pilot.json"
    if phase == "pilot":
        publish(path, blob, allow_identical=True)
        return
    require(path.read_bytes() == blob, "Saved pilot differs from the one-work replay")
    rows = make_report(inputs, set(selected), selected)
    require([r for r in rows["rows"] if r["pmid"] in controls] == pilot["rows"],
            "Pilot differs in the full replay")
    rows.update(pilot_sha256=digest(blob), excluded_pmc_plan_works=len(pmc),
                excluded_pii_plan_works=len(pii), selected_pmc_overlap=len(set(selected) & pmc),
                selected_pii_overlap=len(set(selected) & pii))
    publish(out / "query-plan-full.json", encoded(rows), allow_identical=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.phase, args.root, args.out)


if __name__ == "__main__":
    main()
