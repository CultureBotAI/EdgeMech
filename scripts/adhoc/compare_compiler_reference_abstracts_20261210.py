"""Compare dated compiler-reference leads to retained article text for September originals.

Inputs: #798 occurrence join, #799 field/CORE report, #767 earlier abstracts,
and 20:00 local holdings. Output: private one-original or complete comparison.
Only reads retained files. December 10, 2026.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from authored_publication_worklist_20261210 import BODY, encoded
from bacdive_private_report_20261210 import publish
from compare_three_family_field_holdings_20261210 import COMPILATION
from field_med_abstract_access_20261210 import HOLDINGS, read_json
from verify_bacdive_med_completeness_20261210 import digest, require

JOIN = ("bacdive-current-reference-3527-20261210/joined-full.json",
        "4c0967b89ad1e4843a1351a88d13f83af0aac45400b9c077df61ced98b44108b")
CORE = ("bacdive-field-med-abstracts-20261210/full-item.json",
        "def4a0bf57771559ac05989246a86b08b5a8becb8c7e2b1eedcbbe401c391a50")
PRIOR = ("literature-463-epmc-abstracts-20261210/array-checked-full.json",
         "ae35508d8fff3d626db7e7334430625737f4075b4e0588b06278ecbf585337f7")
PILOT = 3234764


def indexed_sources(field_keys, prior_rows, resources):
    current = {}
    for doi, record in field_keys.items():
        matches = [p for p in record["pairs"] if p["doi_matches"] and p["indexed"]["abstract_sha256"]]
        require(bool(matches) == record["has_exact_core_abstract"], "Inconsistent abstract indicator")
        for pair in matches:
            item = pair["indexed"]
            require(item["doi"] == doi and pair["pmid"] == item["pmid"] and doi not in current,
                    "Expected a unique matching DOI/PMID")
            current[doi] = {"pmid": item["pmid"], "abstract_sha256": item["abstract_sha256"],
                            "response_sha256": item["response_sha256"]}
    prior = {r["doi"]: {"pmid": r["pmid"], "abstract_sha256": r["abstract_text_sha256"],
                        "response_sha256": r["response_sha256"]}
             for r in prior_rows if r["status"] == "verified_abstract" and not r["pmid_conflict"]}
    held = {doi: {host: sorted({r["kind"] for r in rows.get(host, []) if r["kind"] in BODY | {"abstract"}})
                  for host in ("m1", "m5")} for doi, rows in resources.items()}
    held = {doi: hosts for doi, hosts in held.items() if any(hosts.values())}
    return current, prior, held


def compare(row, original, enrolled, current, prior, held):
    require(all(row[k] == original[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family")),
            "Release identity differs between inputs")
    direct = set(original["literal_field_dois"])
    require(COMPILATION in direct, "Enrolled original lacks literal compiler DOI")
    keys = row["current_candidate_dois"]
    require(keys == sorted(set(keys)) and len(keys) in (1, 2)
            and row["unique_current_doi"] == (keys[0] if len(keys) == 1 else None),
            "Current reference ambiguity differs")
    candidates = []
    for doi in keys:
        candidates.append({
            "doi": doi, "literal_field": doi in direct,
            "enrolled_in_field_med": doi in enrolled,
            "same_record_reference": doi in row["same_record_dois"],
            "ambiguous_same_record_reference": doi in row["ambiguous_same_record_dois"],
            "other_record_only_reference": doi in row["other_record_only_dois"],
            "own_bibliography": row["current_candidate_bibliography_on_own_record"][doi],
            "dataset_tier_if_same_doi": row["dataset_tier"] if doi == row["dataset_article_doi"] else None,
            "field_med_abstract": current.get(doi), "earlier_abstract": prior.get(doi),
            "held_text": held.get(doi, {}),
        })
    indirect = {k for k in keys if k not in direct}
    direct_primary = direct - {COMPILATION}
    # Historical leads are recorded independently of whether an article has text.
    historical = {k for k in [row["dataset_article_doi"], *row["same_record_dois"],
                               *row["ambiguous_same_record_dois"], *row["other_record_only_dois"]]
                  if k and k != COMPILATION}
    known = (direct_primary | historical | set(keys)) - {COMPILATION}
    preexisting_text = {k for k in known if k in prior or k in held}
    direct_primary_text = {k for k in direct_primary if k in current or k in prior or k in held}
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family", "target_ids",
                                    "field_pointers", "raw_record_index", "dataset_tier", "dataset_article_doi")},
            "literal_field_dois": sorted(direct), "candidates": candidates,
            "literal_field_text": sorted(k for k in direct if k in current or k in prior or k in held),
            "literal_noncompiler_text": sorted(direct_primary_text),
            "older_candidate_or_historical_lead_text": sorted(preexisting_text),
            "historical_noncompiler_leads": sorted(historical), "indirect_core": sorted(indirect & current.keys())}


def summarize(rows):
    counts = Counter()
    provenance = Counter()
    sources = Counter()
    for r in rows:
        cs = r["candidates"]
        counts["originals"] += 1
        counts["literal_field_text"] += bool(r["literal_field_text"])
        counts["literal_noncompiler_text"] += bool(r["literal_noncompiler_text"])
        counts["any_current_core"] += any(c["field_med_abstract"] for c in cs)
        counts["all_current_core"] += all(c["field_med_abstract"] for c in cs)
        counts["any_current_text_all_tested_sources"] += any(
            c["field_med_abstract"] or c["earlier_abstract"] or c["held_text"] for c in cs)
        counts["older_current_candidate_text"] += any(c["earlier_abstract"] or c["held_text"] for c in cs)
        counts["older_candidate_or_historical_lead_text"] += bool(r["older_candidate_or_historical_lead_text"])
        indirect = bool(r["indirect_core"])
        counts["indirect_core"] += indirect
        counts["indirect_core_without_literal_text"] += indirect and not r["literal_field_text"]
        counts["indirect_core_without_literal_noncompiler_text"] += indirect and not r["literal_noncompiler_text"]
        counts["indirect_core_without_prior_or_literal_noncompiler_text"] += (
            indirect and not r["literal_noncompiler_text"] and not r["older_candidate_or_historical_lead_text"])
        counts["indirect_core_already_reachable_by_historical_lead"] += bool(
            set(r["indirect_core"]) & set(r["historical_noncompiler_leads"]))
        earlier = any(c["earlier_abstract"] or c["held_text"] for c in cs)
        field_med = any(c["field_med_abstract"] for c in cs)
        sources[(earlier, field_med)] += 1
        for c in cs:
            if c["field_med_abstract"] and not c["literal_field"]:
                labels = tuple(k for k in ("same_record_reference", "ambiguous_same_record_reference",
                                           "other_record_only_reference", "own_bibliography",
                                           "dataset_tier_if_same_doi") if c[k])
                provenance["+".join(labels) or "current_only"] += 1
    return {"occurrences": dict(counts), "current_candidate_text_sources": {
        "earlier_only": sources[True, False], "field_med_only": sources[False, True],
        "both": sources[True, True], "neither": sources[False, False]},
        "indirect_core_candidate_provenance_combinations": dict(provenance)}


def run(root, full):
    joined = read_json(root, JOIN)
    core = read_json(root, CORE)
    previous = read_json(root, PRIOR)
    resources = read_json(root, HOLDINGS)
    require(core["source_inputs"]["holdings"] == HOLDINGS[1], "Holdings cutoff differs")
    current, prior, held = indexed_sources(core["field_keys"], previous["rows"], resources["resources"])
    originals = {r["ordinal"]: r for r in core["originals"]}
    rows = joined["rows"]
    require(len(originals) == len(core["originals"]) == 45613 and
            len({r["ordinal"] for r in rows}) == len(rows) == 11154, "Input population differs")
    selected = [compare(r, originals[r["ordinal"]], core["field_keys"], current, prior, held)
                for r in rows if full or r["ordinal"] == PILOT]
    require(len(selected) == (11154 if full else 1), "Incomplete selected population")
    return {"input_sha256": {k: v[1] for k, v in (("compiler", JOIN), ("field_med", CORE),
                                                   ("previous_abstracts", PRIOR), ("holdings", HOLDINGS))},
            "current_reference_query_range": joined["queried_utc_range"],
            "all": summarize(selected), "by_candidate_count": {
                str(n): summarize([r for r in selected if len(r["candidates"]) == n]) for n in (1, 2)},
            "rows": selected, "new_scientific_assessments": 0}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--verified-pilot", type=Path)
    args = ap.parse_args()
    if args.verified_pilot:
        control = args.verified_pilot.read_bytes()
        require(control == encoded(run(args.root, False)), "Saved one-original control differs")
    report = run(args.root, args.verified_pilot is not None)
    if args.verified_pilot:
        require(json.loads(control)["rows"] == [r for r in report["rows"] if r["ordinal"] == PILOT],
                "Control differs within full report")
        report["verified_pilot_sha256"] = digest(control)
    publish(args.out, encoded(report), allow_identical=True)
    print(digest(args.out.read_bytes()), report["all"])


if __name__ == "__main__":
    main()
