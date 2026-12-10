"""Measure article abstract access behind the dated DSMZ compiler references.

Use frozen #798/#799/#800 sources and the earlier verified M1 source catalogue.
Reuse exact CORE records before any anonymous MED search. Retain private source
pages and one row per release occurrence. No scientific assessment. 2026-12-10.
"""

import argparse
import fcntl
import json
import time
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_compiler_reference_abstracts_20261210 import CORE, JOIN
from field_med_abstract_access_20261210 import (
    MED,
    PAGE_SIZE,
    REUSED,
    indexed_row,
    read_json,
    read_page,
    records,
)
from verify_bacdive_med_completeness_20261210 import ENDPOINT, checked_file, digest, require

NEW = ("bacdive-current-reference-bibliography-20261210/full-replayed.json",
       "85ce69acb6851267eb6770dc9fdefd602982484cdc97428e83ba3ec2dc65e721")
CATALOG = ("bacdive-current-reference-bibliography-20261210/m1-stock-2053.json",
           "04db12f82107a56ee3778c1b679fc1564888ebd275ab6df75c09b45cf83be1fc")
BASELINE = ("indirect-compiler-abstract-access-20261210/full-v2.json",
            "239f892a09df97ad7998d5e87942f581e2b21d01494fb586bde2f46fff176e09")
PILOT = 3510386


def enrollment(rows, med, new):
    dois = {doi for row in rows for doi in row["current_candidate_dois"]}
    require(len(dois) == 3527, "Unexpected dated DOI population")
    identities = {doi: {"status": "unmatched_old", "pmid": None} for doi in dois}
    for pair in med["pairs"]:
        doi = pair["doi"]
        if doi in dois:
            require(identities[doi]["pmid"] is None, "Multiple historic exact MED identities")
            identities[doi] = {"status": "frozen_doi_med_pair", "pmid": pair["pmid"]}
    missing = {doi for doi, v in identities.items() if v["pmid"] is None}
    require(len(missing) == 55 and missing == set(new["by_doi"]), "Additional bibliographic scope differs")
    for doi in sorted(missing):
        row = new["by_doi"][doi]
        results = row["epmc_med"]
        if results:
            require(len(results) == 1 and results[0]["doi"] == doi, "Alternate MED identity")
            identities[doi] = {"status": "current_doi_med_pair", "pmid": results[0]["pmid"]}
        else:
            identities[doi]["status"] = row["identity_status"]
    pmids = [v["pmid"] for v in identities.values() if v["pmid"]]
    require(len(set(pmids)) == len(pmids) == 3520 and all(v.isascii() and v.isdecimal() for v in pmids),
            "Expected 3,472 old and 48 additional unique MED identities")
    return identities


def prior_cores(root, library, field, catalog, identities):
    selected = {}
    pages = {}

    def add(raw, sha, origin):
        if sha in pages:
            return
        request = json.loads(raw).get("request", {})
        if (request.get("resultType") or "").lower() != "core":
            return
        _, items = records(raw)
        pages[sha] = origin
        for item in items:
            doi = (item.get("doi") or "").strip().lower()
            pmid = item.get("pmid")
            if not pmid or doi not in identities or pmid != identities[doi]["pmid"]:
                continue
            if item.get("id") != pmid or item.get("source") != "MED":
                continue
            observation = indexed_row(item, sha)
            if doi in selected:
                require(selected[doi]["abstract_sha256"] == observation["abstract_sha256"],
                        "Conflicting archived abstracts for exact identity")
            else:
                selected[doi] = {**observation, "source": origin}

    for page in field["queried_pages"]:
        path = root / "bacdive-field-med-abstracts-20261210/responses" / page["response_file"]
        add(checked_file(path, page["sha256"]), page["sha256"], "#799")
    for name, sha in REUSED.items():
        add(checked_file(root / "literature-463-epmc-abstracts-20261210" / name, sha), sha, "#767")
    for record in catalog.values():
        if record["source_url"] == ENDPOINT and record["media_type"] == "application/json":
            sha = record["object_sha256"]
            path = library / "objects" / "sha256" / sha[:2] / sha
            add(checked_file(path, sha), sha, "saved_M1_CORE")
    return selected, pages


def summarize(rows):
    counters = Counter()
    for row in rows:
        papers = row["candidates"]
        has = [bool(c["abstract_sha256"]) for c in papers]
        counters["originals"] += 1
        counters["at_least_one_abstract"] += any(has)
        counters["all_candidates_have_abstract"] += all(has)
        counters["only_some_candidates_have_abstract"] += any(has) and not all(has)
        counters["no_candidate_has_abstract"] += not any(has)
        counters["earlier_core_abstract_available"] += any(
            c["abstract_sha256"] and c["source"] != "current_query" for c in papers)
    return dict(counters)


def compare_baseline(rows, baseline):
    earlier = {r["ordinal"]: r for r in baseline["rows"]}
    counts = Counter()
    for row in rows:
        old = earlier[row["ordinal"]]
        require(all(row[k] == old[k] for k in ("occurrence_id", "row_sha256", "family")) and
                [c["doi"] for c in row["candidates"]] == [c["doi"] for c in old["candidates"]],
                "Different occurrence or candidates in earlier comparison")
        had_text = any(c["earlier_abstract"] or c["held_text"] or c["field_med_abstract"]
                       for c in old["candidates"])
        has_text = any(c["abstract_sha256"] for c in row["candidates"])
        counts[had_text, has_text] += 1
    return {"newly_covered": counts[False, True], "previously_covered": counts[True, True],
            "still_uncovered": counts[False, False], "earlier_only": counts[True, False]}


def compare(row, direct, identities, observations):
    require(all(row[k] == direct[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family")),
            "Original release identity differs")
    candidates = []
    for doi in row["current_candidate_dois"]:
        identity = identities[doi]
        observed = observations.get(doi, {})
        exact = (observed.get("doi") == doi and observed.get("pmid") == identity["pmid"])
        candidates.append({
            "doi": doi, "pmid": identity["pmid"], "med_mapping": identity["status"],
            "returned_doi": observed.get("doi"), "source": observed.get("source"),
            "response_sha256": observed.get("response_sha256"), "exact_identifiers_returned": exact,
            "abstract_sha256": observed.get("abstract_sha256") if exact else None,
            "literal_field_doi": doi in direct["literal_field_dois"],
            "same_record_reference": doi in row["same_record_dois"],
            "ambiguous_same_record_reference": doi in row["ambiguous_same_record_dois"],
            "other_record_only_reference": doi in row["other_record_only_dois"],
            "own_bibliography": row["current_candidate_bibliography_on_own_record"][doi],
            "matched_dataset_tier": row["dataset_tier"] if doi == row["dataset_article_doi"] else None,
        })
    require(len(candidates) in (1, 2), "Expected one or two distinct current candidates")
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family", "target_ids",
                                    "field_pointers", "raw_record_index", "dataset_tier")}, "candidates": candidates}


def strata(rows):
    grouped = {}
    for row in rows:
        for candidate in row["candidates"]:
            reference = ("same_record" if candidate["same_record_reference"] else
                         "other_record_only" if candidate["other_record_only_reference"] else
                         "ambiguous_same_record" if candidate["ambiguous_same_record_reference"] else "current_only")
            traits = (reference, "own_bibliography_present" if candidate["own_bibliography"] else "own_bibliography_absent",
                      candidate["matched_dataset_tier"] or "no_matching_dataset_lead",
                      "own_field_literal" if candidate["literal_field_doi"] else "indirect")
            group = grouped.setdefault(traits, {"edges": set(), "with_text": set(), "dois": set(), "pairs": 0,
                                                "pairs_with_text": 0})
            group["edges"].add(row["ordinal"])
            group["dois"].add(candidate["doi"])
            group["pairs"] += 1
            if candidate["abstract_sha256"]:
                group["with_text"].add(row["ordinal"])
                group["pairs_with_text"] += 1
    return [{"frozen_reference": traits[0], "own_bibliography": traits[1], "matched_dataset_tier": traits[2],
             "literal_field_status": traits[3], "originals": len(v["edges"]),
             "originals_with_abstract_in_stratum": len(v["with_text"]), "distinct_dois": len(v["dois"]),
             "candidate_links": v["pairs"], "candidate_links_with_abstract": v["pairs_with_text"]}
            for traits, v in sorted(grouped.items())]


def run(root, library, out, full, fetch):
    registry = read_json(root, JOIN)
    source_rows = registry["rows"]
    field = read_json(root, CORE)
    original = {r["ordinal"]: r for r in field["originals"]}
    identities = enrollment(source_rows, read_json(root, MED), read_json(root, NEW))
    retained, archive_pages = prior_cores(root, library, field, read_json(root, CATALOG), identities)
    control, = [r for r in source_rows if r["ordinal"] == PILOT]
    pilot_doi, = control["current_candidate_dois"]
    require(pilot_doi not in retained and identities[pilot_doi]["pmid"], "Pilot must exercise one new MED request")
    todo = sorted((doi for doi, v in identities.items() if doi not in retained and v["pmid"] and doi != pilot_doi),
                  key=lambda doi: int(identities[doi]["pmid"]))
    groups = [[pilot_doi]]
    if full:
        groups += [todo[i:i + PAGE_SIZE] for i in range(0, len(todo), PAGE_SIZE)]
    (out / "responses").mkdir(mode=0o700, exist_ok=True)
    pages = []
    for i, group in enumerate(groups):
        if i and fetch:
            time.sleep(1)
        pmids = [identities[doi]["pmid"] for doi in group]
        found, proof = read_page(out / "responses", pmids, fetch)
        pages.append(proof)
        for doi, pmid in zip(group, pmids, strict=True):
            if pmid in found:
                retained[doi] = {**found[pmid], "source": "current_query"}
    pilot = retained.get(pilot_doi, {})
    require(pilot.get("doi") == pilot_doi and pilot.get("abstract_sha256"), "Failed live-route abstract control")
    rows = [compare(row, original[row["ordinal"]], identities, retained)
            for row in source_rows if full or row["ordinal"] == PILOT]
    require(len({r["ordinal"] for r in rows}) == len(rows) == (11154 if full else 1), "Population differs")
    papers = {c["doi"]: {k: c[k] for k in ("pmid", "med_mapping", "returned_doi", "source", "response_sha256",
                                            "exact_identifiers_returned", "abstract_sha256")}
              for r in rows for c in r["candidates"]}
    return {"input_sha256": {k: p[1] for k, p in (("registry", JOIN), ("field_med", CORE),
            ("old_med", MED), ("additional_med", NEW), ("catalog", CATALOG))},
            "old_core_pages": archive_pages, "new_core_pages": pages, "articles": papers, "strata": strata(rows),
            "all": summarize(rows), "by_candidate_count": {
                str(n): summarize([r for r in rows if len(r["candidates"]) == n]) for n in (1, 2)},
            "rows": rows, "new_scientific_assessments": 0}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--library", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    with (args.out / "reader.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        canary = args.out / "one.json"
        if args.full:
            require(canary.read_bytes() == encoded(run(args.root, args.library, args.out, False, False)),
                    "Stored one-original control differs from offline replay")
        report = run(args.root, args.library, args.out, args.full, args.fetch)
        if args.full:
            require([r for r in report["rows"] if r["ordinal"] == PILOT] == json.loads(canary.read_bytes())["rows"],
                    "One-original control differs within full result")
            report["pilot_sha256"] = digest(canary.read_bytes())
        path = (args.out / "full.json") if args.full else canary
        difference = compare_baseline(report["rows"], read_json(args.root, BASELINE))
        publish(path, encoded(report), allow_identical=True)
        print(path.name, digest(path.read_bytes()), report["all"], difference)


if __name__ == "__main__":
    main()
