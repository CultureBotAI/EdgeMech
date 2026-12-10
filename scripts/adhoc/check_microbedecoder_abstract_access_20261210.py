"""Measure Europe PMC abstract access for #757's enrolled keys, 2026-12-10.

Read pinned holdings, historical title records and bounded API responses; emit a
private per-key comparison with the prior text cutoff. The reader is offline.
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from check_remaining_microbedecoder_titles_20261210 import TITLES_SHA, normalized
from nonblind_six_axis_coverage_20261209 import private_readback
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_retained_citation_titles_20261210 import checked

from edgemech.literature_cache import abstract_text

PILOT = "10.1099/ijsem.0.004924"
INPUTS = {
    "holdings": (
        "microbedecoder-literature-holdings-20261210/checked-full.json",
        "ef00cc4aead964111cbfb674437e6756b5f2c872f3ded7e4958d156a01749c5e",
    ),
    "titles": ("literature-463-citation-audit-20261210/title-corroboration-full.json", TITLES_SHA),
    "replacement": (
        "literature-463-citation-audit-20261210/proposed-primary-DOIs.json",
        "2f81e14272689158cbda5bdc4bed08a5a8db84d8eca2d0e613fbb8a455eb166b",
    ),
    "crossref": (
        "literature-463-remaining-titles-20261210/checked-full.json",
        "1fc62b98fdf29017120e72bddb33bfc5fe37712235375b414c668a5c188b94e0",
    ),
}
NOVEMBER = {
    "literal": (
        "literature-retrieval-v2-full-20261110/documents.json",
        "6639f0c57578f77ee0d4833ea351c18c3ceb64057f3073baee26b7fadc4235de",
    ),
    "candidate": (
        "full-snapshot-review-ledger-20261109/tier2-source-citation-resolution-20261111.json",
        "6cd06e897902c6dd0b260612d10397bfc367c1586d8ce3c879132e09db7b2791",
    ),
}
PAGES = {
    "pilot": "260f102ca3ffe87a9b36f20a3948c62024dc4a3d09cdaa277a57e2ad42f88d09",
    "part1": "db3d3ef89f641f0d4a00e7642bfe9fe9f2aeb2ebe617755297db5bdde5607a04",
    "part2": "f89465759e3f3ff18048c7d3181ebb0adbb4b33194bc509430f167f7dff83fed",
    "part3": "7acec3477aa0ed94ae7ef81e0974b4046f92a5947e0026fd50106fbe7ce42dce",
    "title-pilot": "3307eae15bd6b939eadc731142f2f079daac4ec45d673a796e4fb013f3fb755e",
    "title-misses": "5ac466e1d8d99482a2cb7eba23754568ef5efd50f1766c02db77e075fccf4422",
}


def load_sources(directory, pins):
    return {key: json.loads(checked(directory / path, pin)) for key, (path, pin) in pins.items()}


def enrollment(sources):
    held = {row["doi"]: row for row in sources["holdings"]["rows"]}
    titles = defaultdict(set)
    pmids = defaultdict(set)
    historical = {}
    for r in sources["literal"]:
        key = r["doi"].lower()
        titles[key].add(r["title"])
        if r["pmid"]:
            pmids[key].add(str(r["pmid"]))
    for r in sources["titles"]["rows"]:
        key = r["historical_candidate_doi"]
        historical[key] = r["historical_matched_title"]
        titles[key].add(historical[key])
        for source in r["sources"]:
            if source.get("pmid") and str(source.get("doi", "")).lower() == key:
                pmids[key].add(str(source["pmid"]))
    for r in sources["candidate"]["resolutions"]:
        key = (r["resolved_doi"] or "").lower().removeprefix("doi:")
        if r["resolved_pmid"]:
            pmids[key].add(r["resolved_pmid"].removeprefix("PMID:"))
    for r in sources["crossref"]["rows"]:
        item = r["provider_record"]
        titles[r["doi"]].add(" ".join(item["title"] + item.get("subtitle", [])))
    for proposal in sources["replacement"]["proposals"]:
        for name in ("historical_candidate", "proposed_primary"):
            item = proposal[name]
            titles[item["doi"]].add(item["title"])
            pmids[item["doi"]].add(str(item["pmid"]))
    if len(held) != 73 or not all(titles[k] for k in held):
        raise ValueError("Incomplete title enrollment")
    return held, titles, pmids, historical


def query(field, values):
    return " OR ".join(f'{field}:"{value}"' for value in values)


def page(directory, name, expected):
    response = json.loads(checked(directory / f"{name}.response", PAGES[name]))
    request = response["request"]
    records = response["resultList"]["result"]
    if (
        request["queryString"] != expected
        or request["resultType"] != "core"
        or request["pageSize"] != 100
        or request["cursorMark"] != "*"
        or type(response["hitCount"]) is not int
        or not isinstance(records, list)
        or response["hitCount"] != len(records)
        or len(records) > request["pageSize"]
    ):
        raise ValueError("Query or completeness mismatch")
    return records


def doi_records(records, enrolled):
    result = {}
    for record in records:
        key = record["doi"].lower()
        if (
            key not in enrolled
            or key in result
            or record["source"] != "MED"
            or record["id"] != record["pmid"]
            or not record["pmid"].isdigit()
        ):
            raise ValueError("Unexpected or duplicate DOI or MED identity")
        result[key] = record
    return result


def compare(record, expected_titles, expected_pmids):
    if record is None:
        return {"status": "not_returned_by_doi_or_tested_title"}
    title_ok = normalized(record["title"]) in {normalized(t) for t in expected_titles if t}
    pmid_ok = not expected_pmids or expected_pmids == {record["pmid"]}
    text = abstract_text(record.get("abstractText") or "")
    have_text = bool(normalized(text)) and normalized(text) not in {
        "no abstract available",
        "abstract not available",
        "no abstract",
    }
    identity_ok = title_ok and pmid_ok
    return {
        "status": (
            "identity_needs_review"
            if not identity_ok
            else "verified_abstract"
            if have_text
            else "verified_record_without_abstract"
        ),
        "pmid": record["pmid"],
        "title": record["title"],
        "enrolled_title_matches": title_ok,
        "previous_pmids": sorted(expected_pmids),
        "pmid_conflict": not pmid_ok,
        "abstract_characters": len(text) if have_text and identity_ok else 0,
        "abstract_text_sha256": digest(text.encode()) if have_text and identity_ok else None,
    }


def previous_depth(held):
    kinds = {
        r["kind"]
        for r in held["managed_records"]
        if r["state"] == "verified_local_bytes" and r["doi_alias_count"] == 1
    }
    kinds.update(doc["kind"] for doc in (held["november_retrieval"] or {}).get("documents", []))
    return sorted(kinds & {"abstract", "pdf", "fulltext", "oa_fulltext"})


def pmc_pdf_locator(record):
    """Return the free PDF link advertised for the same deposited article."""
    pmcid = record.get("pmcid") or ""
    if not re.fullmatch(r"PMC[1-9][0-9]*", pmcid) or record.get("hasPDF") != "Y":
        return None
    ids = record.get("fullTextIdList", {}).get("fullTextId", [])
    if record.get("inPMC") != "Y" or not isinstance(ids, list) or pmcid not in ids:
        return None
    url = f"https://europepmc.org/articles/{pmcid}?pdf=render"
    for link in record.get("fullTextUrlList", {}).get("fullTextUrl", []):
        if (
            link.get("url") == url
            and link.get("site") == "Europe_PMC"
            and link.get("documentStyle") == "pdf"
            and link.get("availabilityCode") in {"F", "OA"}
        ):
            return {
                "pmcid": pmcid,
                "url": url,
                "availability_code": link["availabilityCode"],
                "indexed_open_access": record.get("isOpenAccess"),
            }
    return None


def locator_summary(rows):
    primary = set()
    text = set()
    for row in rows:
        for role, ordinals in row["occurrences_by_role"].items():
            if role == "historical_correction_notice":
                continue
            if row["pmc_pdf_locator"]:
                primary.update(ordinals)
            if row["previous_text_kinds"] or row["status"] == "verified_abstract":
                text.update(ordinals)
    return {
        "doi_keys_with_indexed_pdf": sum(bool(r["pmc_pdf_locator"]) for r in rows),
        "originals_with_indexed_primary_pdf": len(primary),
        "originals_with_indexed_primary_pdf_without_prior_or_current_text": len(primary - text),
    }


def rollup(rows):
    coverage = defaultdict(set)
    for row in rows:
        for role, ids in row["occurrences_by_role"].items():
            coverage["all"].update(ids)
            if role != "historical_correction_notice":
                if row["previous_text_kinds"]:
                    coverage["prior"].update(ids)
                if row["status"] == "verified_abstract":
                    coverage["abstract"].update(ids)
    return {
        "keys_by_status": dict(Counter(r["status"] for r in rows)),
        "keys_by_role_and_status": {
            role: dict(Counter(r["status"] for r in rows if role in r["occurrences_by_role"]))
            for role in sorted({k for r in rows for k in r["occurrences_by_role"]})
        },
        "originals": len(coverage["all"]),
        "prior_text_originals": len(coverage["prior"]),
        "previously_without_text": len(coverage["all"] - coverage["prior"]),
        "current_abstract_originals": len(coverage["abstract"]),
        "additional_originals_with_abstract": len(coverage["abstract"] - coverage["prior"]),
        "previous_text_or_current_abstract": len(coverage["prior"] | coverage["abstract"]),
        "remaining_without_verified_text": len(
            coverage["all"] - coverage["prior"] - coverage["abstract"]
        ),
    }


def audit(root, november, pages, full, pmc_locators=False):
    sources = {**load_sources(root, INPUTS), **load_sources(november, NOVEMBER)}
    held, titles, pmids, historical = enrollment(sources)
    parts = {"pilot": [PILOT]}
    if full:
        rest = sorted(set(held) - {PILOT})
        parts.update({f"part{i + 1}": rest[i * 24 : (i + 1) * 24] for i in range(3)})
    rows = []
    misses = []
    for name, keys in parts.items():
        retrieved = doi_records(page(pages, name, query("DOI", keys)), keys)
        for key in keys:
            record = retrieved.get(key)
            result = compare(record, titles[key], pmids[key])
            if pmc_locators:
                result["pmc_pdf_locator"] = (
                    pmc_pdf_locator(record) if result["status"].startswith("verified_") else None
                )
            rows.append(
                {
                    "doi": key,
                    "response_sha256": PAGES[name],
                    **result,
                    "occurrences_by_role": held[key]["occurrences_by_role"],
                    "previous_text_kinds": previous_depth(held[key]),
                }
            )
            if key not in retrieved:
                misses.append(key)
        if name == "pilot":
            pilot = retrieved[PILOT]
    used = list(parts)
    if full:
        if page(pages, "title-pilot", query("TITLE", [abstract_text(pilot["title"])])) != [pilot]:
            raise ValueError("Title control differs from original DOI record")
        if page(pages, "title-misses", query("TITLE", [historical[k] for k in sorted(misses)])):
            raise ValueError("Title fallback returned records requiring adjudication")
        used.extend(["title-pilot", "title-misses"])
    return {
        "scope": "Selected source availability; no new article-body requests or scientific review.",
        "prior_inputs": {k: pin for k, (_, pin) in (INPUTS | NOVEMBER).items()},
        "pages": {k: PAGES[k] for k in used},
        "rows": rows,
        "summary": rollup(rows) | (locator_summary(rows) if pmc_locators else {}),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "november", "pages", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--verified-pilot", type=Path)
    p.add_argument(
        "--pmc-locators", action="store_true", help="Include indexed free PMC PDF locators"
    )
    args = p.parse_args()
    full = args.verified_pilot is not None
    result = audit(args.root, args.november, args.pages, full, args.pmc_locators)
    if full:
        control = audit(args.root, args.november, args.pages, False, args.pmc_locators)
        private_readback(args.verified_pilot, encoded(control))
        if result["rows"][0] != control["rows"][0]:
            raise ValueError("Pilot differs")
    data = encoded(result)
    save_once(args.out, data)
    private_readback(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
