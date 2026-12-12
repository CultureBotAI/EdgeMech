"""Project saved PMC article identifiers onto a previously sealed case-linked worklist.

EdgeMech #321, 2026-12-12. Supply the evidence root and a private output
directory. Run the first case-linked pilot, reopen its digest, then run full.
"""

import argparse
import os
import re
from pathlib import Path

from compare_pmc_front_identifiers_20261212 import (
    deposit,
    digest,
    json_bytes,
    pinned_json,
    row,
    source,
)

WORKLIST = ("case-item-source-coverage-93-20261212/verified/worklist.json",
            "0ba08870cc589077814dd4fe8da03241ef51968eb38320825c7ef005882685c8")
REPORT = ("pmc-front-identifiers-64-20261212/verified/full.json",
          "2a854d57405b3fd5fda23eca360945d0b6ec199f43d1d1937457bb332a8bd641")
PLAN = ("pmc-front-matter-bibliography-20261211/full-plan.json",
        "fed2df770a1be055c1a22d24050cd900b525243bec50e9153e06d230fe9cbc3d")
PILOT = ("25221424", "/12581/External links/literature/42", 3278882)


def project(position, actual, planned, directory):
    uid, ptr = position["pmid"], position["item_pointer"]
    native_path = re.fullmatch(r"(/(?:0|[1-9]\d*))/External links/literature(?:/(?:0|[1-9]\d*))?", ptr)
    if (set(position["coverage"]) != {"pmc_plan"} or actual["pmid"] != uid or
            not native_path or position["record_pointer"] != native_path[1] or
            ptr not in planned["native_items"] or planned["needs_front_matter"] is not True or
            planned["pmcid"] != position["coverage"]["pmc_plan"]["pmcid"]):
        raise ValueError("Different planned case or native bibliography position")
    prior = position["coverage"]["pmc_plan"]
    indices = (prior["converter_result_index"], planned["converter_result_index"])
    if (any(type(i) is not int or i < 0 for i in indices) or indices[0] != indices[1] or
            prior["converter_response_sha256"] != planned["converter_response_sha256"]):
        raise ValueError("Different prior identifier-converter source")
    observed = source(directory, uid, planned["pmcid"], offline=True)
    if json_bytes(row(uid, planned, observed, "PMC front matter")) != json_bytes(actual):
        raise ValueError("Direct PMC article projection differs from the sealed evidence row")
    return {"pmid": uid, "pmcid": planned["pmcid"], "record_pointer": position["record_pointer"],
            "item_pointer": ptr, "cases": position["cases"], "direct_article_ids": observed["article_ids"],
            "doi_status": actual["doi_status"], "article_id_dois": actual["article_id_dois"],
            "observed_utc": actual["observed_utc"], "xml_path": f"{uid}/front.xml",
            "xml_sha256": actual["xml_sha256"], "receipt_path": f"{uid}/receipt.json",
            "receipt_sha256": actual["receipt_sha256"], "full_result_pointer": "/results/" + uid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=True, mode=0o700)
    prior, actual, planned = [pinned_json(args.root / k, sha) for k, sha in (WORKLIST, REPORT, PLAN)]
    if actual["plan_sha256"] != PLAN[1] or len(actual["results"]) != 64 or actual["native_items"] != 71:
        raise ValueError("Different PMC cohort")
    positions = [r for r in prior["rows"] if "pmc_plan" in r["coverage"]]
    if (len(prior["rows"]) != 93 or len(positions) != 5 or
            len({r["pmid"] for r in positions}) != 5 or sum(len(r["cases"]) for r in positions) != 5):
        raise ValueError("Different case-linked subset")

    def lookup(pos):
        uid = pos["pmid"]
        return project(pos, actual["results"][uid], planned["by_pmid"][uid], (args.root / REPORT[0]).parent)

    control, = [r for r in positions if (r["pmid"], r["item_pointer"]) == PILOT[:2]]
    if [r["ordinal"] for r in control["cases"]] != [PILOT[2]]:
        raise ValueError("Different control case")
    measured = lookup(control)
    pins = {"prior_worklist": WORKLIST, "pmc_full": REPORT, "prior_pmc_plan": PLAN}
    pilot = {"inputs": pins, "row": measured}
    if args.phase == "pilot":
        deposit(args.out / "pilot.json", pilot)
        return
    saved_pilot = (args.out / "pilot.json").read_bytes()
    if digest(saved_pilot) != args.pilot_sha256 or saved_pilot != json_bytes(pilot):
        raise ValueError("Saved case-linked pilot differs")
    rows = [measured] + [lookup(r) for r in positions if r is not control]
    off = prior["primary_pmc_observation"]
    same = actual["results"][off["pmid"]]
    if (off["matched_among_93"] is not False or same["origin"] != "prior source receipt" or
            same["pmcid"] != off["pmcid"] or same["xml_sha256"] != off["source_sha256"] or
            same["native_items"] != [off["item_pointer"]] or same["article_id_dois"]):
        raise ValueError("Different off-cohort primary observation")
    result = {"inputs": pins, "pilot_sha256": args.pilot_sha256, "rows": rows,
              "dated_prior_counts": prior["exclusive_counts"],
              "observed_case_linked_pmc_items": len(rows),
              "distinct_originals": sorted({c["ordinal"] for r in rows for c in r["cases"]}),
              "direct_doi_empty": sum(not r["article_id_dois"] for r in rows),
              "direct_doi_nonempty": sum(bool(r["article_id_dois"]) for r in rows),
              "separate_prior_pmc": off,
              "scope": "Direct identifiers deposited in five article front-matter records, shared as record bibliography."}
    deposit(args.out / "five-actuals.json", result)


if __name__ == "__main__":
    main()
