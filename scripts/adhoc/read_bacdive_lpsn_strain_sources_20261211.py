"""Read checked September nomenclatural source evidence for an original or private operator cohort, 2026-12-11."""

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_lpsn_bibliography_20261211 import DATABASE_DOI
from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked

FULL = "222aa11ba2c4330f31c390e169cd8df73a18c9fe7aa015aeacd517f564616bb4"
ROSTER = "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0"


def key_stats(values, roster):
    return dict(distinct=len(values), in_literal_bacdive=len(values & roster),
                outside_literal_bacdive=len(values - roster),
                noncanonical=sorted(v for v in values if not re.fullmatch(r"10\.[0-9]{4,9}/\S+", v)),
                multiple_doi_stems=sorted(v for v in values if len(re.findall(r"10\.[0-9]{4,9}/", v)) > 1))


def select(report, row):
    used = {row["target"]}
    used.update(no for raw in row["raw_records"] for hit in raw["gss_matches"] for no in hit["chain"])
    return dict(original=row, lpsn_sources={key: report["lpsn_sources"][key] for key in sorted(used)})


def grouped(report, roster):
    counts, first, original_dois, list_dois = Counter(), {}, set(), set()
    graph = {}
    for rid, a in report["lpsn_sources"].items():
        graph[rid] = {s["publication"].lower() for s in a["released_publication_occurrences"]}
    original_ids = set()
    varieties = defaultdict(Counter)
    for r in report["originals"]:
        if r["ordinal"] in original_ids:
            raise ValueError("Repeated physical ordinal")
        original_ids.add(r["ordinal"])
        a = report["lpsn_sources"][r["target"]]
        values = graph[r["target"]]
        doi = (a.get("publication_doi") or "").lower()
        pmid = str(a.get("publication_pmid") or "")
        list_doi = (a.get("ijsem_list_doi") or "").lower()
        if doi:
            original_dois.add(doi)
        if list_doi:
            list_dois.add(list_doi)
        labels = {
            "database_field": r["unique_field_owner_doi_keys"] == [DATABASE_DOI],
            "top_level_doi": bool(doi),
            "top_level_doi_repeats_graph_endpoint": bool(doi) and "doi:" + doi in values,
            "top_level_pmid_repeats_graph_endpoint": bool(pmid) and "pmid:" + pmid in values,
            "top_level_doi_and_pmid_repeat_graph_endpoints": bool(doi and pmid) and {"doi:" + doi, "pmid:" + pmid} <= values,
            "top_level_doi_noncanonical_literal": bool(doi) and not re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi),
            "top_level_no_doi_or_pmid": not (doi or pmid),
            "only_list_has_doi": bool(list_doi) and not doi,
            "top_level_and_list_same_doi": bool(doi and list_doi) and doi == list_doi,
            "separately_identified_emendation": any(e.get("publication_doi") for e in a.get("emendations", [])),
            "redirected": r["source_disposition"] == "redirected_correct",
            "retained_noncurrent": r["source_disposition"] == "retained_noncurrent",
            "new_species_publication_and_graph_ids": a.get("proposed_as") == "sp. nov." and bool(doi and pmid)
                                                     and {"doi:" + doi, "pmid:" + pmid} <= values,
        }
        for kind, present in labels.items():
            counts[kind] += int(present)
            if present and kind not in first:
                first[kind] = r
        varieties["name_field"].update([r["raw_records"][0]["name_field"].rsplit("/", 1)[-1]])
        varieties["publication_kind"].update([a.get("publication_kind") or "absent"])
        varieties["field_reference_count"].update([str(len(r["raw_records"][0]["field_references"]))])
    controls = ("redirected", "retained_noncurrent", "only_list_has_doi",
                "new_species_publication_and_graph_ids", "top_level_doi_noncanonical_literal")
    return dict(originals=len(original_ids), counts=dict(counts), groups=dict(varieties),
                source_key_comparison={"publication": key_stats(original_dois, roster),
                                       "list": key_stats(list_dois, roster),
                                       "both_roles": key_stats(original_dois & list_dois, roster),
                                       "either_role": key_stats(original_dois | list_dois, roster)},
                controls={k: select(report, first[k]) for k in controls if k in first})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ordinal", type=int)
    p.add_argument("--roster", type=Path, help="Pinned typed BacDive DOI inventory for the cohort readback")
    a = p.parse_args()
    report = json.loads(gzip.decompress(checked(a.full, FULL)))
    if a.ordinal is None:
        if not a.roster:
            p.error("Cohort readback requires --roster")
        roster = set(gzip.decompress(checked(a.roster, ROSTER)).decode().splitlines())
        if len(roster) != 84671:
            raise ValueError("Different typed DOI population")
        result = grouped(report, roster)
        result["roster_sha256"] = ROSTER
    else:
        matches = [r for r in report["originals"] if r["ordinal"] == a.ordinal]
        if len(matches) != 1:
            raise ValueError("Original outside the eligible family")
        result = select(report, matches[0])
    result["lookup_sha256"] = FULL
    publish(a.out, (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())


if __name__ == "__main__":
    main()
