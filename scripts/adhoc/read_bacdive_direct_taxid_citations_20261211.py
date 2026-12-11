"""Extract one source packet or qualified control totals from the frozen direct TaxID lookup, 2026-12-11."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from trace_bacdive_direct_taxid_citations_20261211 import checked, select

FULL = "57fa5efece3b6f090c56e28cca92ed21d0be88fe99dc0be255b28100f2932418"


def controls(report):
    first, counts = {}, Counter()
    roles = defaultdict(set)
    spans = Counter()
    for citation in report["citations"].values():
        for item in citation["doi_literals"]:
            column = {"text": "citation_text", "url": "url"}[item["column"]]
            start, end = item["span"]
            if citation[column][start:end] != item["literal"]:
                raise ValueError("DOI span differs from the reported native citation field")
            spans[item["column"]] += 1
            roles[item["column"]].add(item["key"])
    for row in report["originals"]:
        tax = report["taxa"][row["target"]]
        refs = row["name_field_identifiers"]
        raw = report["raw_records"][str(row["record_index"])]
        cite = [report["citations"][v["cit_id"]] for v in tax["citations"]]
        native_dois = {v["key"] for c in cite for v in c["doi_literals"]}
        pattern = (
            ("new_taxon_bibliography_without_direct_field_article",
             bool(cite) and not any(row[k][f] for k in ("numeric_field_identifiers", "name_field_identifiers")
                                    for f in ("doi", "pmid"))),
            ("name_owner_doi_matches_taxon_citation_and_numeric_target_matches",
             bool(native_dois.intersection(refs["doi"])) and row["selected_numeric_status"] == "same_target"),
            ("retired_native_taxid", row["native_taxid_status"] == "merged"),
            ("missing_numeric_with_prior_individual_rejection",
             row["selected_numeric_status"] == "no_selected_raw_id" and row["historical_418"]
             and row["historical_418"]["independent_rejection"]),
            ("no_citation_on_active_taxid", not cite and row["native_taxid_status"] == "active"),
            ("multiple_matching_numeric_items", len(row["exact_numeric_indices"]) > 1),
            ("multiple_matching_species_items", len(row["exact_species_indices"]) > 1),
            ("field_owner_with_ambiguous_item", any(link["resolution"] != "unique"
                 for key, idxs in (("numeric", row["exact_numeric_indices"]), ("classification", row["exact_species_indices"]))
                 for i in idxs for link in raw[key][i]["links"])),
        )
        for key, test in pattern:
            counts[key] += int(bool(test))
            if test and key not in first:
                first[key] = dict(ordinal=row["ordinal"], occurrence_id=row["occurrence_id"],
                                  row_sha256=row["row_sha256"], target=row["target"])
    doi_like = {v["key"] for c in report["citations"].values() for v in c["doi_literals"]}
    return dict(summary=report["summary"], groups=dict(counts), examples=first, verified_native_doi_spans=dict(spans),
                native_doi_literal_keys_by_column={k: len(v) for k, v in roles.items()},
                distinct_native_doi_like_ending_punctuation=sum(k.endswith((".", ",", ";", ":")) for k in doi_like))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ordinal", type=int)
    a = p.parse_args()
    report = json.loads(gzip.decompress(checked(a.full, FULL)))
    if a.ordinal is None:
        result = controls(report)
    else:
        matches = [r for r in report["originals"] if r["ordinal"] == a.ordinal]
        if len(matches) != 1:
            raise ValueError("Original is outside the verified direct TaxID roster")
        result = select(report, matches[0])
    result["lookup_sha256"] = FULL
    result["inputs"] = report["inputs"]
    publish(a.out, (json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode())


if __name__ == "__main__":
    main()
