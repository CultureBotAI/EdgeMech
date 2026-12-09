"""Find assembly edges whose BacDive references contain only LPSN and strain datasets.

EdgeMech, 2026-12-09. Inputs are the corrected #427 inventory and the open
LPSN article deposited with PMC. Write a private list of source-field gaps without
assigning a scientific verdict. Eligibility and occurrence IDs come from #427.
"""

import argparse
import gzip
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once

FULL = "74981bdbb05f1c35821bd7d486b066ded46b0717d0d793f4f96f2c9927658f5b"
ARTICLE = "c32760ab6eae2a79b4e65a28565f5aacca4d4d9b8379dd888854b94fdd71149d"
DOI = "10.1099/ijsem.0.004332"
ACCESSION = re.compile(r"(?<![A-Za-z0-9_])GC[AF]_[0-9]+(?:\.[0-9]+)?(?![A-Za-z0-9_]|\.[0-9])")
CANARY = 8143194
KNOWN_PRIMARY = "9af63f4e574404db4e833a1282181ccbdb9f9d3a0744c51f07bc8c6f9655f0d8"


def article_body(xml):
    root = ET.fromstring(xml)
    (article,) = root.findall(".//{*}metadata/{*}article")
    meta = article.find("./{*}front/{*}article-meta")
    ids = {e.get("pub-id-type"): e.text for e in meta.findall("{*}article-id")}
    if (ids.get("pmid"), ids.get("pmcid"), ids.get("doi")) != ("32701423", "PMC7723251", DOI):
        raise ValueError("Unexpected primary document identity")
    (body,) = article.findall("{*}body")
    # Preserve inline formatting within paragraphs, and explicit boundaries
    # between blocks. Include cells/captions and section titles as well.
    blocks = [
        "".join(element.itertext())
        for element in body.iter()
        if element.tag.rsplit("}", 1)[-1] in {"p", "title", "td", "th", "caption"}
    ]
    if not blocks or not any("LPSN" in block for block in blocks):
        raise ValueError("Missing expected article body")
    return {
        "doi": DOI,
        "pmid": ids["pmid"],
        "pmcid": ids["pmcid"],
        "article_type": article.get("article-type"),
        "paragraphs": len(body.findall(".//{*}p")),
        "top_level_sections": ["".join(e.itertext()) for e in body.findall("./{*}sec/{*}title")],
        "literal_assembly_accessions": sorted(set(ACCESSION.findall("\n".join(blocks)))),
    }


def keys_for_record(record):
    return {
        m["normalized_doi"]
        for m in record["typed_mentions"]
        if m["role"] in {"reference_doi", "bibliography_doi"}
        and m["resource_type"] != "straininfo_strain_dataset"
    }


def assess(inventory, article, phase, prior=None):
    if inventory["format"] != "edgemech-microbedecoder-assembly-record-dois/v2":
        raise ValueError("Requires the corrected record lookup")
    keys = {r["raw_index"]: keys_for_record(r) for r in inventory["bacdive_source_records"]}
    accessions = set(article["literal_assembly_accessions"])
    counts, gaps, reuse = Counter(), [], []
    for row in inventory["release_occurrences"]:
        if phase == "canary" and row["ordinal"] != CANARY:
            continue
        counts["eligible_occurrences_examined"] += 1
        indices = row["citation_record_indices"]
        if len(indices) != 1:
            counts["no_unique_citation_record"] += 1
            continue
        references = keys[indices[0]]
        if DOI not in references:
            counts["no_typed_lpsn_article"] += 1
            continue
        counts["cites_lpsn_article"] += 1
        if row["assembly"] in accessions:
            counts["exact_version_in_article_body"] += 1
        if references == {DOI}:
            gaps.append(
                {
                    "ordinal": row["ordinal"],
                    "occurrence_id": row["occurrence_id"],
                    "assembly": row["assembly"],
                    "citation_record_index": indices[0],
                }
            )
            if prior is not None and prior["occurrence_id"] == row["occurrence_id"]:
                if (prior["ordinal"], prior["identity"]["versioned_assembly"]["assembly"]) != (
                    row["ordinal"],
                    row["assembly"],
                ):
                    raise ValueError("Previous source assessment belongs to a different assembly")
                paper = prior["identity"]["primary_article"]
                reuse.append(
                    {
                        "ordinal": row["ordinal"],
                        "occurrence_id": row["occurrence_id"],
                        "doi": paper["doi"],
                        "pmcid": paper["pmcid"],
                        "locator": paper["locator"],
                    }
                )
    if prior is not None and len(reuse) != 1:
        raise ValueError("Expected one verified source from the bound prior assessment")
    if phase == "canary" and [r["ordinal"] for r in gaps] != [CANARY]:
        raise ValueError("Expected source-bound LPSN-only canary")
    return {
        "phase": phase,
        "inventory_sha256": FULL,
        "article_sha256": ARTICLE,
        "article": article,
        "counts": dict(counts),
        "only_lpsn_after_separating_straininfo": len(gaps),
        "source_field_gap_occurrences": gaps,
        "prior_assessment_sha256": KNOWN_PRIMARY if prior is not None else None,
        "independently_located_primary_examples": reuse,
        "outstanding_acquisition_count": None,
        "scope": "Typed DOI fields, known StrainInfo identifiers and deposited article body text. "
        "Other citation fields, external strain records and additional publications require review.",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--article", required=True, type=Path)
    parser.add_argument("--phase", required=True, choices=("canary", "full"))
    parser.add_argument("--known-primary-assessment", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    original = json.loads(gzip.decompress(checked(args.inventory, FULL)))
    prior = (
        json.loads(checked(args.known_primary_assessment, KNOWN_PRIMARY))
        if args.known_primary_assessment
        else None
    )
    result = assess(original, article_body(checked(args.article, ARTICLE)), args.phase, prior)
    data = encoded(result)
    save_once(args.out, data)
    if args.out.is_symlink() or args.out.stat().st_mode & 0o077 or args.out.read_bytes() != data:
        raise ValueError("Private saved result differs")
    print(digest(data), result["counts"], result["only_lpsn_after_separating_straininfo"])
