"""Join dated primary-source readings to September's 463 literature originals, 2026-12-10.

Inputs are the #784 frozen cohort and locator index, plus a private source-note
manifest with enumerated ordinals and file digests. Output is a private coverage
ledger and the individual assertions still lacking text. No network or grading.
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from audit_microbedecoder_literature_citations_20261210 import COHORT, ORIGINALS
from nonblind_six_axis_coverage_20261209 import private_readback
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from read_microbedecoder_pmc_claims_20261210 import LOCATORS
from verify_retained_citation_titles_20261210 import checked

from edgemech.census import _metadata
from edgemech.evidence_campaign import load_cohort


def join(index, cohort, readings, root, selected=None):
    sources = defaultdict(dict)
    for paper in index["rows"]:
        for role, ordinals in paper["occurrences_by_role"].items():
            for ordinal in ordinals:
                if paper["doi"] in sources[ordinal]:
                    raise ValueError("Repeated DOI for the same release original")
                sources[ordinal][paper["doi"]] = {
                    "role": role,
                    "prior_text_kinds": paper["previous_text_kinds"],
                    "indexed_abstract": paper["status"] == "verified_abstract",
                }
    if set(sources) != {row["row_number"] for row in cohort}:
        raise ValueError("Article index differs from the physical cohort")

    for addition in readings:
        ordinals = addition["ordinals"]
        if not ordinals or len(ordinals) != len(set(ordinals)):
            raise ValueError("Empty or repeated reading identities")
        if selected is not None:
            if selected not in ordinals:
                continue
            ordinals = [selected]
        doi = addition["doi"]
        extent = addition["extent"]
        if extent not in {"article_passages", "publisher_abstract", "indexed_abstract_excerpt"}:
            raise ValueError("Unknown reading extent")
        note = (root / addition["note"]).resolve()
        if not note.is_relative_to(root.resolve()):
            raise ValueError("Reading outside the evidence directory")
        data = checked(note, addition["sha256"]).decode()
        for ordinal in ordinals:
            source = sources.get(ordinal, {}).get(doi)
            if source is None or source["role"] == "historical_correction_notice":
                raise ValueError("Reading does not match an enrolled primary citation")
            if not re.search(rf"(?<!\d){ordinal}(?!\d)", data):
                raise ValueError("Reading note does not identify the physical original")
            if "reading" in source:
                raise ValueError("Repeated reading for the same article and original")
            source["reading"] = {k: addition[k] for k in ("extent", "note", "sha256", "url")}

    result = []
    for occurrence in cohort:
        ordinal = occurrence["row_number"]
        if selected is not None and ordinal != selected:
            continue
        articles = sources[ordinal]
        has_text = any(
            source["role"] != "historical_correction_notice"
            and (source["prior_text_kinds"] or source["indexed_abstract"] or "reading" in source)
            for source in articles.values()
        )
        result.append(
            {
                "ordinal": ordinal,
                "occurrence_id": occurrence["occurrence_id"],
                "row_sha256": occurrence["row_sha256"],
                "subject": occurrence["labels"]["subject_label"],
                "object": occurrence["labels"]["object_label"],
                "source_column": occurrence["fields"]["source_column"],
                "articles": articles,
                "has_verified_text": has_text,
            }
        )
    return sorted(result, key=lambda item: item["ordinal"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("occurrences", "locators", "readings", "evidence-root", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--ordinal", type=int)
    choice.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    readings = args.readings.read_bytes()
    cohort_dir = args.occurrences.parent
    if args.occurrences.name != "occurrences.json":
        parser.error("Expected the original cohort occurrences.json")
    checked(cohort_dir / "manifest.json", COHORT)
    manifest, cohort, _ = load_cohort(cohort_dir)
    if manifest["occurrences_sha256"] != ORIGINALS:
        parser.error("Unexpected September cohort")
    index = json.loads(checked(args.locators, LOCATORS))
    additions = json.loads(readings)
    provenance = {"occurrences": ORIGINALS, "locators": LOCATORS, "readings": digest(readings)}
    ordinal = args.ordinal
    if args.verified_pilot is not None:
        _, pilot = _metadata(args.verified_pilot)
        ordinal = pilot["rows"][0]["ordinal"]
    if type(ordinal) is not int or not any(ordinal in item["ordinals"] for item in additions):
        parser.error("The pilot must have an enrolled article reading")
    selected = join(index, cohort, additions, args.evidence_root, selected=ordinal)
    if len(selected) != 1:
        parser.error("Pilot outside the frozen cohort")
    report = {"source_sha256": provenance, "rows": selected}
    if args.verified_pilot is not None:
        private_readback(args.verified_pilot, encoded(report))
        rows = join(index, cohort, additions, args.evidence_root)
        pending = [row["ordinal"] for row in rows if not row["has_verified_text"]]
        report = {
            "source_sha256": provenance,
            "rows": rows,
            "originals_with_text": len(rows) - len(pending),
            "originals_without_text": pending,
            "new_formal_credit": 0,
        }
    data = encoded(report)
    save_once(args.out, data)
    private_readback(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
