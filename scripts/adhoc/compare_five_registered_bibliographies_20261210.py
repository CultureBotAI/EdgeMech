"""Compare five DSMZ article registrations with the retained MED and BacDive records.

Read the pinned #800 response comparison, #798 occurrence bindings, two original
Europe PMC responses and the frozen strain JSON. Save one private article or the
full five-article correspondence, including the 14 individual edges. 2026-12-10.
"""

import argparse
import json
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_current_bacdive_reference_bibliography_20261210 import JOINED, normalize_title
from compare_two_bacdive_reference_literals_20261210 import UNRESOLVED
from prepare_bacdive_citation_20261208 import objects
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, raw_accessions
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = "10.1099/ijs.0.016733-0"
ABSTRACT_REPORT = "8ac67a6f1c451714c9b27ad29336ff37fe1316c7fdcdf75b54828071ed6cc263"
TWO_STRAINS = "593c9c8c304094448253efd03e2d72491479cf97faeca9967b26c7e65313ce35"
ERRATA_IMAGE = "e4155242d772e8200eb4b7e265cc7d8e94520e290120dabe5a4ca4357b398238"
PAGES = {
    "2c454dacb5039cac2fa823829178ab45a47c643586bf479d22d39fee06944a9c":
        "f962674ffb5027f8d7a3d680c8a6780157f48cc7638ac7a5ddca6aff6951d918",
    "9a569626bccbe1b488dbc314c9727b0baac4707a7b85dff54fdd306ebe188d7b":
        "ebcef071e3cac895df1f83a57e952a70ca3f26e2e698fdbdb04279d879434be8",
}


def matching_article(literal, source, indexed):
    registration, = source["crossref"]
    require(registration["doi"] == literal and registration["resource_type"] == "journal-article"
            and not source["epmc_med"], "Original registration or exact MED status differs")
    title = normalize_title(registration["title"])
    matches = [record for record in indexed if normalize_title(record["title"]) == title]
    require(len(matches) == 1, "A unique corresponding MED article title is required")
    article = matches[0]
    require(article["doi"] != literal and article["source"] == "MED"
            and article["id"] == article["pmid"], "Alternative MED identity differs")
    return {key: article[key] for key in
            ("doi", "pmid", "title", "authorString", "journalTitle", "journalVolume", "issue", "pageInfo", "pubYear")}


def strain_comparison(index, raw, article):
    base = f"/{index}/External links/literature"
    entries = objects(raw.get("External links", {}).get("literature"), base)
    bibliography = [
        {"pointer": pointer, "title": entry.get("title"), "doi": entry.get("DOI"),
         "pmid": entry.get("Pubmed-ID")}
        for pointer, entry in entries
        if str(entry.get("Pubmed-ID")) == article["pmid"]
        or (entry.get("DOI") or "").lower() == article["doi"]
    ]
    require(any((entry["doi"] or "").lower() == article["doi"] and str(entry["pmid"]) == article["pmid"]
                and normalize_title(entry["title"] or "") == normalize_title(article["title"])
                for entry in bibliography), "The same strain bibliography item must identify the article")
    taxon = raw["Name and taxonomic classification"]
    return {"bacdive_id": raw["General"]["BacDive-ID"], "raw_record_index": index,
            "species": taxon["species"], "designation": taxon.get("strain designation"),
            "collections": [{"pointer": p, "literal": value} for p, value, _ in raw_accessions(raw, index)],
            "bibliography_matches": bibliography}


def reconcile_remaining(root, cases):
    abstracts = json.loads(checked_file(root / "compiler-med-abstract-access-20261210/full.json",
                                        ABSTRACT_REPORT))
    separate = json.loads(checked_file(root / "bacdive-two-unresolved-identifiers-20261210/both-bound.json",
                                       TWO_STRAINS))

    def identity(row):
        return (row["ordinal"], row["occurrence_id"], row["row_sha256"], row["family"])

    without_text = {identity(row) for row in abstracts["rows"]
                    if not any(c["abstract_sha256"] for c in row["candidates"])}
    publisher = {identity(row) for case in cases.values() for row in case["originals"]}
    alternative = {identity(row) for case in separate["cases"] for row in case["originals"]}
    require(len(without_text) == 20 and len(publisher) == 14 and len(alternative) == 6
            and not publisher & alternative and publisher | alternative == without_text,
            "The two independently traced sets must partition the residual release occurrences")
    return {"total_originals": len(abstracts["rows"]), "exact_doi_pmid_abstract": abstracts["all"]["at_least_one_abstract"],
            "additional_publisher_article_correspondence": len(publisher),
            "alternative_strain_bibliography_only": len(alternative)}


def compare(root, raw_path, one):
    checked_file(root / "bacdive-five-registered-title-matches-20261210/publisher-preview-2646.gif", ERRATA_IMAGE)
    source = json.loads(checked_file(
        root / "bacdive-current-reference-bibliography-20261210/full.json", UNRESOLVED))["by_doi"]
    direct = json.loads(checked_file(
        root / "bacdive-current-reference-3527-20261210/joined-full.json", JOINED))
    originals = {r["ordinal"]: r for r in direct["rows"]}
    indexed = []
    for name, sha in PAGES.items():
        path = root / "bacdive-pubmed-identity-20261210/pages" / (name + ".json")
        indexed.extend(json.loads(checked_file(path, sha))["resultList"]["result"])
    candidates = sorted(k for k, v in source.items() if v["identity_status"] == "REGISTERED_NO_MED_RESULT")
    require(PILOT in candidates and len(candidates) == 5, "Expected the five unresolved exact MED lookups")
    cases = {}
    target_strains = {}
    for literal in ([PILOT] if one else candidates):
        evidence = source[literal]
        article = matching_article(literal, evidence, indexed)
        rows = []
        for r in evidence["current_originals"]:
            row = originals[r["ordinal"]]
            require(row["unique_current_doi"] == literal and row["target_ids"] == evidence["current_reference_ids"]
                    and all(row[k] == r[k] for k in ("occurrence_id", "family", "row_sha256")),
                    "Compilation row and registered reference differ")
            rows.append({k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family",
                                              "raw_record_index", "field_pointers", "target_ids")})
            target_strains.setdefault(row["raw_record_index"], set()).add(literal)
        cases[literal] = {"registration_title": evidence["crossref"][0]["title"], "indexed_article": article,
                          "exact_med_lookup": evidence["identity_status"], "originals": rows, "strains": []}
    for index, raw in iter_records(raw_path):
        for literal in sorted(target_strains.get(index, ())):
            case = cases[literal]
            case["strains"].append(strain_comparison(index, raw, case["indexed_article"]))
    require(all({s["raw_record_index"] for s in c["strains"]} == {r["raw_record_index"] for r in c["originals"]}
                for c in cases.values()), "Missing original strain record")
    ids = [r["occurrence_id"] for c in cases.values() for r in c["originals"]]
    require(len(set(ids)) == len(ids) == (2 if one else 14), "Unexpected occurrence population")
    report = {"raw_sha256": RAW_SHA, "registry_sha256": UNRESOLVED, "joined_sha256": JOINED,
              "errata_image_sha256": ERRATA_IMAGE, "med_responses": PAGES, "articles_by_dsmz_doi": cases,
              "new_scientific_assessments": 0}
    if not one:
        report["source_coverage"] = reconcile_remaining(root, cases)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--one", action="store_true")
    selection.add_argument("--verified-one", type=Path)
    args = parser.parse_args()
    if args.verified_one:
        pilot_bytes = args.verified_one.read_bytes()
        require(pilot_bytes == encoded(compare(args.root, args.raw, True)), "Saved pilot differs from replay")
    result = compare(args.root, args.raw, args.one)
    if args.verified_one:
        require(result["articles_by_dsmz_doi"][PILOT] == json.loads(pilot_bytes)["articles_by_dsmz_doi"][PILOT],
                "Expanded comparison differs on pilot")
        result["verified_pilot_sha256"] = digest(pilot_bytes)
    publish(args.out, encoded(result))
    print(digest(args.out.read_bytes()), len(result["articles_by_dsmz_doi"]))


if __name__ == "__main__":
    main()
