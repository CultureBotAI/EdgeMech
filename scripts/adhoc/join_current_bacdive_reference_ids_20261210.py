"""Join dated RDF reference identities to frozen compiler field and article roles, 2026-12-10.

Uses the authenticated 11,154 occurrence register, #775 dataset/bibliography, the
frozen typed mentions and a selected RDF lookup. Outputs private metadata only.
"""

import argparse
import json
import os
import re
import stat
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_compilation_article_holdings_20261210 import MENTIONS, bibliography
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

REFERENCES = "d8fb886ef38fe9f856f3025ea5e1d8a79d4d356541a7fb01e8d143738c2f4823"
HOLDINGS = "a9b9992539b24a9d65004dc7ea683941ebf3e8cccf6e04f1a0a17dc1533858b5"
PILOT = 3510386
STATUSES = {"NO_REFERENCE", "UNCONFIRMED_TYPE", "NO_DOI", "UNIQUE_DOI", "CONFLICT"}


def target_refs(source, required):
    refs = source["references"]
    require(set(refs) == required, "Current lookup differs from enrolled target IDs")
    for number, ref in refs.items():
        require(number.isascii() and number.isdigit() and str(int(number)) == number
                and number == ref["reference_id"], "Reference identity differs")
        status = ref["status"]
        require(status in STATUSES and type(ref["rdf_reference"]) is bool, "Invalid reference status")
        for prefix in ("doi", "pmid"):
            values = ref[prefix + "_keys"]
            components = [*ref["identifier_" + prefix + "s"], *ref["url_" + prefix + "s"]]
            require(values == sorted(set(components)) and all(isinstance(v, str) and v for v in values),
                    "Reference values disagree with component evidence")
        unique = ref["doi_keys"][0] if len(ref["doi_keys"]) == 1 else None
        qualified = ref["rdf_reference"] and unique is not None and len(ref["pmid_keys"]) <= 1
        require((status == "UNIQUE_DOI") == qualified
                and ref["unique_doi"] == (unique if qualified else None), "Invalid unique DOI")
    return refs


def record_index(row):
    pointers = row["field_pointers"]
    owners = [re.match(r"^/(0|[1-9][0-9]*)/.+", pointer) for pointer in pointers]
    require(owners and all(owners), "Expected a record index on every field pointer")
    indices = {int(owner[1]) for owner in owners}
    require(len(indices) == 1, "Field pointers cross records")
    index, = indices
    if "raw_record_index" in row:
        require(type(row["raw_record_index"]) is int and row["raw_record_index"] == index,
                "Explicit record index differs from field pointers")
    return index


def compare(row, prior, refs, bibliography_by_key):
    for key in ("ordinal", "occurrence_id", "row_sha256", "family", "tier", "article_doi", "field_pointers"):
        require(row[key] == prior[key], "Frozen occurrence or source role differs")
    ids = row["target_ids"]
    require(ids and len(ids) == len(set(ids)), "Empty or repeated source targets")
    idx, article = record_index(prior), prior["article_doi"]
    source = [refs[n] for n in ids]
    candidates = sorted({k for ref in source for k in ref["doi_keys"]})
    pmids = sorted({k for ref in source for k in ref["pmid_keys"]})
    if row["unsupported_id"] or any(ref["status"] != "UNIQUE_DOI" for ref in source):
        state = "HELD_OR_INCOMPLETE_TARGET"
    elif len(candidates) != 1 or len(pmids) > 1:
        state = "DISAGREEING_TARGETS"
    else:
        state = "UNIQUE_CURRENT_DOI"
    key = candidates[0] if state == "UNIQUE_CURRENT_DOI" else None
    paths = {k: sorted(set(bibliography_by_key.get((idx, k), []))) for k in candidates}
    if article is not None:
        require(sorted(set(bibliography_by_key.get((idx, article), [])))
                == sorted(set(prior["bibliography_pointers"])), "Frozen dataset article bibliography differs")
    return {
        **{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family", "target_ids",
                               "field_pointers", "same_record_dois", "ambiguous_same_record_dois",
                               "ambiguous_local_binding", "other_record_only_dois", "unsupported_id")},
        "raw_record_index": idx,
        "dataset_tier": prior["tier"],
        "dataset_article_doi": article,
        "dataset_row": prior["dataset_row"],
        "dataset_article_bibliography_pointers": prior.get("bibliography_pointers"),
        "current_reference_statuses": {n: refs[n]["status"] for n in ids},
        "current_candidate_dois": candidates,
        "current_candidate_pmids": pmids,
        "current_candidate_bibliography_on_own_record": paths,
        "current_resolution": state,
        "unique_current_doi": key,
        "current_equals_strict_dataset_article": (
            key == article if key and article and prior["tier"] == "strict" else None
        ),
        "current_in_frozen_same_record_reference_dois": key in row["same_record_dois"] if key else None,
        "current_in_frozen_other_record_only_dois": key in row["other_record_only_dois"] if key else None,
    }


def run(args):
    cohort = json.loads(checked_file(args.references, REFERENCES))["originals"]
    prior_rows = json.loads(checked_file(args.holdings, HOLDINGS))["originals"]
    mentions = checked_file(args.mentions, MENTIONS)
    current = json.loads(checked_file(args.lookup, args.lookup_sha256))
    require(current["cohort_sha256"] == REFERENCES and current["new_scientific_assessments"] == 0,
            "Unexpected lookup population")
    prior = {r["ordinal"]: r for r in prior_rows}
    require(len(prior) == len(prior_rows) == len(cohort) == 11154
            and {r["ordinal"] for r in cohort} == prior.keys(), "Historical occurrence roster differs")
    if args.ordinal is not None:
        require(args.ordinal == PILOT, "Expected enrolled physical control")
        cohort = [r for r in cohort if r["ordinal"] == PILOT]
    ids = {n for r in cohort for n in r["target_ids"]}
    require(ids == {"28677"} if args.ordinal is not None else len(ids) == 3527, "Target enrollment differs")
    refs = target_refs(current, ids)
    wanted = set()
    for row in cohort:
        source = prior[row["ordinal"]]
        keys = {key for n in row["target_ids"] for key in refs[n]["doi_keys"]}
        if source["article_doi"]:
            keys.add(source["article_doi"])
        index = record_index(source)
        wanted.update((index, key) for key in keys)
    bib = bibliography([{"raw_record_index": i, "article_doi": k} for i, k in wanted], mentions)
    rows = [compare(r, prior[r["ordinal"]], refs, bib) for r in cohort]
    report = {
        "frozen_references_sha256": REFERENCES, "dataset_cohort_sha256": HOLDINGS,
        "mentions_sha256": MENTIONS, "current_lookup_sha256": args.lookup_sha256,
        "queried_utc_range": current["queried_utc_range"], "endpoint": current["endpoint"],
        "target_ids": len(ids), "rows": rows,
        "current_resolution_counts": dict(Counter(r["current_resolution"] for r in rows)),
        "new_scientific_assessments": 0,
    }
    if args.verified_pilot:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(args.verified_pilot, flags), "rb") as handle:
            held = os.fstat(handle.fileno())
            require(stat.S_ISREG(held.st_mode) and stat.S_IMODE(held.st_mode) == 0o600,
                    "Expected private saved control")
            control = handle.read()
        p = json.loads(control)
        match = [r for r in rows if r["ordinal"] == PILOT]
        require(p["rows"] == match and len(match) == 1 and p["target_ids"] == 1
                and p["frozen_references_sha256"] == REFERENCES and p["dataset_cohort_sha256"] == HOLDINGS
                and p["mentions_sha256"] == MENTIONS and p["endpoint"] == current["endpoint"],
                "Saved control differs from full")
        report["verified_pilot_sha256"] = digest(control)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("references", "holdings", "mentions", "lookup", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--lookup-sha256", required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--ordinal", type=int)
    scope.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    report = run(args)
    blob = encoded(report)
    publish(args.out, blob)
    print(digest(blob), len(report["rows"]), report["target_ids"])


if __name__ == "__main__":
    main()
