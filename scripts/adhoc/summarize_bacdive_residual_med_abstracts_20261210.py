"""Reconcile private abstract evidence across all exact September MED pairs.

Inputs: the validated residual report, its frozen selection, and the separately
verified compiler cohort. Output: private counts and a DOI-keyed index of
individual PMID observations and their source hashes. December 10, 2026.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import read_json
from measure_bacdive_residual_med_abstracts_20261210 import SELECTION
from verify_bacdive_med_completeness_20261210 import checked_file, require

COMPILER = (
    "compiler-med-abstract-access-20261210/full.json",
    "8ac67a6f1c451714c9b27ad29336ff37fe1316c7fdcdf75b54828071ed6cc263",
)


def summarize(selection, compiler, residual):
    pending = {(r["doi"], r["pmid"]): r for r in residual["rows"]}
    require(len(pending) == len(residual["rows"]), "Duplicate measured pair")
    active = {
        (doi, article["pmid"]): article
        for doi, article in compiler["articles"].items()
        if article["med_mapping"] == "frozen_doi_med_pair"
    }
    statuses, key_status, roles = Counter(), defaultdict(set), defaultdict(set)
    by_doi = {}
    used = set()
    for row in selection["rows"]:
        doi, pmid = row["doi"], row["pmid"]
        key = (doi, pmid)
        require(key not in used, "Duplicate prior enrollment")
        used.add(key)
        state = row["selection"]
        abstract_sha = None
        response_hashes = []
        if state == "active_separate_owner":
            article = active.pop(key)
            require(
                article["exact_identifiers_returned"] and article["returned_doi"] == doi,
                "Compiler CORE identity differs",
            )
            abstract_sha = article["abstract_sha256"]
            response_hashes = [article["response_sha256"]]
            status = "EXACT_ABSTRACT" if abstract_sha else "EXACT_NO_ABSTRACT"
        elif state == "previously_measured_CORE":
            (abstract_sha,) = {r["abstract_sha256"] for r in row["prior_core"]}
            response_hashes = sorted({r["response_sha256"] for r in row["prior_core"]})
            status = "EXACT_ABSTRACT" if abstract_sha else "EXACT_NO_ABSTRACT"
        elif state == "other_retained_publication_text":
            status = (
                "HELD_ABSTRACT_CORE_UNMEASURED"
                if any(s.endswith("_abstract") for s in row["prior_text_sources"])
                else "HELD_OTHER_TEXT_CORE_UNMEASURED"
            )
        else:
            require(state == "unmeasured_for_this_enrollment", "Unknown selection state")
            measured = pending.pop(key)
            status = measured["status"]
            abstract_sha = measured["abstract_sha256"]
            response_hashes = [measured["core_response_sha256"]]
        member = by_doi.setdefault(doi, {"raw_role_counts": row["raw_role_counts"], "pairs": []})
        require(member["raw_role_counts"] == row["raw_role_counts"], "Raw roles differ for one DOI")
        member["pairs"].append(
            {
                "pmid": pmid,
                "selection": state,
                "status": status,
                "abstract_sha256": abstract_sha,
                "core_response_sha256": response_hashes,
                "prior_text_sources": row["prior_text_sources"],
            }
        )
        statuses[status] += 1
        key_status[doi].add(status)
        roles[doi].update(k for k, n in row["raw_role_counts"].items() if n)
    require(not active and not pending, "Observed data outside target")
    combinations = Counter("+".join(sorted(v)) for v in key_status.values())
    strata = defaultdict(Counter)
    for doi, role_set in roles.items():
        scope = (
            "any_field_link"
            if "unique_field_link" in role_set
            else "bibliography_only"
            if role_set == {"bibliography"}
            else "other_reference_roles"
        )
        strata[scope]["distinct_keys"] += 1
        strata[scope]["exact_CORE_abstract"] += "EXACT_ABSTRACT" in key_status[doi]
        strata[scope]["held_abstract_CORE_unmeasured"] += (
            "HELD_ABSTRACT_CORE_UNMEASURED" in key_status[doi]
        )
    return {
        "pairs": len(used),
        "keys": len(key_status),
        "statuses_by_pair": dict(statuses),
        "status_combinations_by_key": dict(combinations),
        "key_roles": dict(strata),
        "by_doi": by_doi,
        "new_scientific_assessments": 0,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--residual", type=Path, required=True)
    cli.add_argument("--residual-sha256", required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    data = json.loads(gzip.decompress(checked_file(args.residual, args.residual_sha256)))
    require(
        data["scope"] == "full" and data["selection_sha256"] == SELECTION[1],
        "Need the complete verified residual report",
    )
    result = summarize(read_json(args.root, SELECTION), read_json(args.root, COMPILER), data)
    result["input_sha256"] = {
        "selection": SELECTION[1],
        "compiler": COMPILER[1],
        "residual": args.residual_sha256,
    }
    raw = encoded(result)
    publish(
        args.out,
        gzip.compress(raw, mtime=0) if args.out.suffix == ".gz" else raw,
        allow_identical=True,
    )


if __name__ == "__main__":
    main()
