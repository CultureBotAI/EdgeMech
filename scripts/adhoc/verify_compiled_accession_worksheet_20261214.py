"""Check the Figshare worksheet row for row and report coverage (EdgeMech, December 14, 2026).

Run from the new worksheet directory under the evidence root. Inputs are originals.tsv
and the signed predecessor, accession evidence and 1,188 physical lookup. Outputs CSV.
"""

import csv
import sys
from pathlib import Path

import duckdb
from compiled_article_citations_20261214 import ACCESSION_PINS, identity, rows, verified_sources

PREDECESSOR = "figshare-complete-citation-worksheet-1185-20261214/issued/originals.tsv"
PHYSICAL = "release-citation-lookup-1188-20261214/full/citations.duckdb"
SOURCE_PINS = {
    PREDECESSOR: "2ecd485a6e73b7bba739e4a8dc82cf86cc78105d2c72ec76515c23622a6c443c",
    PHYSICAL: "840f6b7bc29a27ea420f641c0cadbd34d29d42ee5383ff9a8dd1d09d5c9dfc20",
    **ACCESSION_PINS,
}


def expected_row(old, evidence):
    if old["linkage"] != "row_unresolved" or old["dataset_row"]:
        raise ValueError(f"Previously assigned dataset row for {old['ordinal']}")
    return {
        **old,
        "dataset_row": evidence["dataset_row"],
        "linkage": "confirmed_by_accession_and_type_deposits",
        "additional_row_evidence": evidence["dataset_16s_accession"]
        + "|"
        + evidence["corroborated_deposits"],
        "additional_field_comparison": evidence["additional_field_comparison"],
        "deposited_article_cell": evidence["deposited_article_cell"],
        "interpretation": "printed_doi_and_type_article_corroborated",
        "whole_cell_roster_work": evidence["dataset_citation_work"],
        "dataset_citation_work": evidence["dataset_citation_work"],
        "independently_identified_article_work": evidence["independently_identified_article_work"],
        "citation_native_lines": evidence["citation_native_lines"],
        "citation_prior_compiler_routes": evidence["citation_prior_compiler_routes"],
        "citation_field_qualified": evidence["citation_field_qualified"],
        "identified_native_lines": evidence["citation_native_lines"],
        "identified_prior_compiler_routes": evidence["citation_prior_compiler_routes"],
        "identified_field_qualified": evidence["citation_field_qualified"],
    }


def verify_rows(previous, current, accessions):
    remaining = dict(accessions)
    for old, new in zip(previous, current, strict=True):
        key = identity(old)
        evidence = remaining.pop(key, None)
        expected = old if evidence is None else expected_row(old, evidence)
        if list(old) != list(new) or new != expected:
            raise ValueError(f"Unexpected original or changed column at {key[0]}")
    if remaining:
        raise ValueError("Accession evidence includes originals outside the predecessor")


def coverage(worksheet):
    with verified_sources(worksheet.parent.parent, SOURCE_PINS) as snapshot:
        current = list(rows(worksheet))
        accessions = {}
        for name in ACCESSION_PINS:
            for entry in rows(snapshot / name):
                key = identity(entry)
                if key in accessions:
                    raise ValueError(f"Two accession claims for original {key[0]}")
                accessions[key] = entry
        verify_rows(rows(snapshot / PREDECESSOR), current, accessions)
        ordinals = [int(row["ordinal"]) for row in current]
        with duckdb.connect(str(snapshot / PHYSICAL), read_only=True) as db:
            status = dict(
                db.execute(
                    "SELECT ordinal, status FROM ordinal_status WHERE ordinal IN (SELECT unnest(?::int[]))",
                    [ordinals],
                ).fetchall()
            )
    linked = [r for r in current if r["dataset_row"]]
    cited = [r["dataset_citation_work"] for r in current if r["dataset_citation_work"]]
    identified = {r["independently_identified_article_work"] for r in current} - {""}
    return {
        "physical_originals": len(current),
        "newly_linked_originals": len(accessions),
        "with_dataset_row": len(linked),
        "dataset_rows": len({r["dataset_row"] for r in linked}),
        "with_cited_work": len(cited),
        "cited_works": len(set(cited)),
        "independently_identified_works": len(identified),
        "missing_dataset_row": len(current) - len(linked),
        "missing_row_article": sum(not r["dataset_citation_work"] for r in linked),
        "status_differences_since_1185": sum(
            status[int(r["ordinal"])] != int(r["status_1185"]) for r in current
        ),
    }


if __name__ == "__main__":
    result = coverage(Path.cwd() / "originals.tsv")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(result), lineterminator="\n")
    writer.writeheader()
    writer.writerow(result)
