"""Read the released assertions attached to one retained PMC paper locator (EdgeMech #780).

Inputs are the frozen September cohort, native citation audit and PMC locator
report. Output is a private per-paper inventory for comparing the article with
the original assertions. No retrieval or scientific grading. 2026-12-10.
"""

import argparse
import json
from pathlib import Path

from audit_microbedecoder_literature_citations_20261210 import COHORT, ORIGINALS
from nonblind_six_axis_coverage_20261209 import private_readback
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_retained_citation_titles_20261210 import checked

from edgemech.evidence_campaign import load_cohort

LOCATORS = "b510f484e79f6930c91eea9d8b9629690625911ea82462512d58f058ca36c06e"
NATIVE = "d31f562aca4f2ab0b2fd6b86e0a205b4dabb388b8c8c1e9d89c5469cbd142086"


def claim(row, audit, role):
    fields = row["fields"]
    if (row["occurrence_id"], row["row_sha256"], fields["source_column"]) != (
        audit["occurrence_id"],
        audit["row_sha256"],
        audit["source_column"],
    ):
        raise ValueError("Released assertion and native citation audit disagree")
    return {
        "ordinal": row["row_number"],
        "occurrence_id": row["occurrence_id"],
        "row_sha256": row["row_sha256"],
        "paper_role": role,
        "subject_label": row["labels"]["subject_label"],
        "object_label": row["labels"]["object_label"],
        **{
            name: fields[name]
            for name in (
                "subject",
                "predicate",
                "object",
                "value",
                "value_encoding",
                "source_record",
                "source_column",
                "source_citation",
                "source_citation_base64",
                "publications",
            )
        },
        **{
            name: audit[name]
            for name in (
                "producer_rows",
                "native_record",
                "native_value_sha256",
                "native_citation_sha256",
            )
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cohort", "locators", "native-audit", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--doi", required=True)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--ordinal", type=int, help="Read one original associated with the article")
    select.add_argument(
        "--verified-pilot", type=Path, help="Expand the saved lowest-ordinal result"
    )
    args = parser.parse_args()

    doi = args.doi.strip().lower()
    index = json.loads(checked(args.locators, LOCATORS))
    articles = [r for r in index["rows"] if r["doi"] == doi and r["pmc_pdf_locator"]]
    if len(articles) != 1:
        parser.error("Expected one enrolled DOI with a retained PMC PDF locator")
    article = articles[0]
    roles = {n: role for role, numbers in article["occurrences_by_role"].items() for n in numbers}
    if args.ordinal is not None and args.ordinal not in roles:
        parser.error("The selected ordinal is outside this article's enrollment")
    checked(args.cohort / "manifest.json", COHORT)
    manifest, originals, _ = load_cohort(args.cohort)
    if manifest["occurrences_sha256"] != ORIGINALS:
        raise ValueError("Unexpected September cohort")
    by_number = {row["row_number"]: row for row in originals}
    audit = json.loads(checked(args.native_audit, NATIVE))
    native = {row["ordinal"]: row for row in audit["rows"]}
    metadata = {
        "doi": doi,
        "pmid": article["pmid"],
        "title": article["title"],
        "locator": article["pmc_pdf_locator"],
        "med_response_sha256": article["response_sha256"],
        "source_sha256": {
            "locator_index": LOCATORS,
            "occurrences": ORIGINALS,
            "native_audit": NATIVE,
        },
        "scope": "Published source locator and released claims. Article contents require separate inspection.",
    }
    numbers = [args.ordinal] if args.ordinal is not None else sorted(roles)
    rows = [claim(by_number[n], native[n], roles[n]) for n in numbers]
    if args.verified_pilot:
        private_readback(args.verified_pilot, encoded(metadata | {"rows": rows[:1]}))
    data = encoded(metadata | {"rows": rows})
    save_once(args.out, data)
    private_readback(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
