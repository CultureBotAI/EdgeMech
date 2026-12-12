"""Offline cross-product of the retained five-result Crossref searches and unresolved v8 native works.

2026-12-12, EdgeMech #321. Run pilot, reopen its hash, then full. Output only
plausible pairs, their bibliographic field comparisons and source pointers.
"""

import argparse
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_crossref_bibliographic_search_20261212 import evaluate, folded
from unresolved_crossref_comparison_sources_20261212 import (
    INPUTS,
    bibliography,
    loaded,
    native_works,
    registry,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "18667846"


def match_basis(fields, native, work, state):
    if state != "rejected_search_hit":
        return state
    serial = fields["issn"] == "agree" or (
        fields["issn"] == "missing" and fields["venue"] == "agree"
    )
    same_start = fields["first_page"] == "agree" or fields["article_number"] == "agree"
    if serial and fields["volume"] == fields["year"] == "agree" and same_start:
        return "candidate_matching_serial_year_volume_start"
    # Similar text helps locate records with different subtitles. It never decides identity.
    overlap = (
        fields["ordered_byline"] == "agree"
        or serial
        or same_start
        or (fields["volume"] == fields["year"] == "agree")
    )
    titles = [native["title"], native["vernacular_title"]]
    for n in titles:
        if not n:
            continue
        a = folded(n)
        for t in work.get("title", []) + work.get("original-title", []):
            b = folded(t)
            if not a or not b:
                continue
            threshold = 0.88 if overlap else 0.94
            if not set(a.split()) & set(b.split()):
                continue
            sm = SequenceMatcher(None, a, b, autojunk=False)
            if (
                sm.real_quick_ratio() >= threshold
                and sm.quick_ratio() >= threshold
                and sm.ratio() >= threshold
            ):
                return "candidate_similar_title"
    return None


def compare_one(uid, native, items, registry_works, queried, prior):
    candidates = []
    for doi, rec in sorted(registry_works.items()):
        result = evaluate(
            native, rec["item"], 0, additional_native_issns=(native["esummary"]["issn"],)
        )
        f = result["fields"]
        basis = match_basis(f, native["efetch"], rec["item"], result["state"])
        if basis:
            candidates.append(
                {"doi": doi, "basis": basis, "fields": f, "positions": rec["positions"]}
            )
    return {
        "pmid": uid,
        "prior_query_target": uid in queried,
        "native_items": items,
        "source": native["evidence"],
        "pubmed_scope": native["scope"],
        "native_article_pii": native["pii"]["article_ids"],
        "esummary_pii": native["summary_pii"],
        "candidates": candidates,
        "prior_registry_leads": prior[uid]["registry_leads"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("--root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--pilot-sha256")
    args = p.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    items, prior = bibliography(args.root)
    regs, queried = registry(loaded(args.root, "crossref"))
    native = native_works(args.root, items, {PILOT})
    control = compare_one(PILOT, native[PILOT], items[PILOT], regs, queried, prior)
    expected = next(c for c in control["candidates"] if c["doi"] == "10.1016/j.syapm.2007.10.003")
    require(
        expected["basis"] == "candidate_similar_title"
        and expected["fields"]["ordered_byline"] == "agree"
        and expected["fields"]["first_page"] == "differ",
        "Different genuine control",
    )
    pilot = encoded({"inputs": INPUTS, "row": control})
    if args.phase == "pilot":
        publish(args.out / "pilot.json", pilot, allow_identical=True)
        return
    require(
        args.pilot_sha256 and checked_file(args.out / "pilot.json", args.pilot_sha256) == pilot,
        "Different persisted control",
    )
    others = native_works(args.root, items, set(items) - {PILOT})
    results = [control] + [
        compare_one(k, v, items[k], regs, queried, prior) for k, v in others.items()
    ]
    counts, extents = {}, Counter()
    for r in results:
        k = "prior_73" if r["prior_query_target"] else "outside_73"
        c = counts.setdefault(k, Counter())
        c["pmids"] += 1
        c["native_positions"] += len(r["native_items"])
        c["compared_registered_doi_pairs"] += len(regs)
        c["candidate_pairs"] += len(r["candidates"])
        if r["candidates"]:
            c["pmids_with_candidates"] += 1
            c["positions_with_candidates"] += len(r["native_items"])
        extents[r["pubmed_scope"]] += 1
    docs = {
        "inputs": INPUTS,
        "pilot_sha256": digest(pilot),
        "counts": counts,
        "pubmed_extents": extents,
        "distinct_registered_dois": len(regs),
        "registered_positions": sum(len(v["positions"]) for v in regs.values()),
        "candidate_rows": [r for r in results if r["candidates"]],
        "scope": "Work-level registration comparisons; candidate flags do not assign an identity.",
    }
    publish(args.out / "comparison.json", encoded(docs), allow_identical=True)


if __name__ == "__main__":
    main()
