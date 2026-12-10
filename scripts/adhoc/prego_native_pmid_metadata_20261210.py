"""Resolve the remaining native PREGO PMIDs from #823 against Europe PMC metadata.

Replay authenticated local sources before querying residual PMIDs in grouped LITE
requests. Private outputs retain source occurrence order and citation identifiers.
December 10, 2026. No abstract or article body is requested or projected.
"""

import argparse
import gzip
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_bacdive_pubmed_identities_20261210 import parse, search_query
from field_med_abstract_access_20261210 import ENDPOINT, REUSED, read_json
from index_bacdive_citation_sources_20261210 import confirm_saved_pilot
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PINS = {
    "native": ("prego-citation-text-access-20261210/full.json.gz",
               "97f1938768257d3fd65351910099faa7e4eeb73925ab35f5e4464416dc609fc2"),
    "index": ("bacdive-citation-source-index-20261210/all-final.json.gz",
              "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8"),
    "lite": ("bacdive-pubmed-identity-20261210/full-after-671.json.gz",
             "af97719e6dcb94e40a5eae3ec30f4bc90ac17d845d368f2fd09d2faad986f4da"),
    "fields": ("bacdive-field-med-abstracts-20261210/full-item.json",
               "def4a0bf57771559ac05989246a86b08b5a8becb8c7e2b1eedcbbe401c391a50"),
    "compiler": ("compiler-med-abstract-access-20261210/full.json",
                 "8ac67a6f1c451714c9b27ad29336ff37fe1316c7fdcdf75b54828071ed6cc263"),
    "residual": ("bacdive-residual-med-abstracts-20261210/full.json.gz",
                 "e68126fb702f302b371b093667691a1cc44bef8df35ecc42e64e3286e029f7a6"),
    "external": ("bacdive-current-reference-bibliography-20261210/full-replayed.json",
                 "85ce69acb6851267eb6770dc9fdefd602982484cdc97428e83ba3ec2dc65e721"),
    "exception": ("bacdive-exception-article-access-20261210/epmc-full.json",
                  "3e8fc8f8bc7b11a8344ebc14824c8dc393f320bc61a8740419fbb6b114bcf5cb"),
    "stock": ("prego-native-pmid-metadata-20261210/m1-catalog.json",
              "e80f1f9a58d97208143434c2ed2d4b29bbd89bfa42285018d00da250e2658316"),
}
PILOT = "27549662"
PILOT_ORDINAL = 7182822
FLAGS = ("isOpenAccess", "inPMC", "inEPMC", "hasPDF", "hasSuppl", "hasBook")


def prior_pages(root, library):
    """Yield source bytes only from the named export manifests or catalog."""
    for group, field in (("fields", "queried_pages"), ("compiler", "new_core_pages"),
                         ("residual", "pages"), ("exception", "pages"), ("lite", "pages"),
                         ("external", "queries")):
        folder = root / Path(PINS[group][0]).parent
        for page in read_json(root, PINS[group])[field]:
            if group == "lite":
                yield folder / "pages" / (page["query_sha256"] + ".json"), page["response_sha256"]
            elif group == "external":
                if page["provider"] == "epmc_med":
                    yield folder / ("epmc_med-" + digest(page["url"].encode()) + ".response"), page["sha256"]
            elif group == "exception":
                yield folder / "europe-pmc" / page["file"], page["sha256"]
            else:
                yield folder / "responses" / page["response_file"], page["sha256"]
    for name, sha in REUSED.items():
        yield root / "literature-463-epmc-abstracts-20261210" / name, sha
    for entry in read_json(root, PINS["stock"]).values():
        if entry["source_url"] == ENDPOINT and entry["media_type"] == "application/json":
            sha = entry["object_sha256"]
            yield library / "objects" / "sha256" / sha[:2] / sha, sha


def projection(item):
    pmid = item["pmid"]
    require(item["source"] == "MED" and item["id"] == pmid and pmid.isascii()
            and pmid.isdecimal() and pmid == str(int(pmid)), "Invalid MED identity")
    require(isinstance(item.get("title"), str) and item["title"].strip(), "Missing MED title")
    pmcid = item.get("pmcid")
    if pmcid is not None:
        require(pmcid.startswith("PMC") and pmcid[3:].isascii() and pmcid[3:].isdecimal(),
                "Unexpected PMCID")
    flags = {k: item.get(k) for k in FLAGS}
    require(all(v in ("Y", "N", None) for v in flags.values()), "Unknown availability flag")
    return {"pmid": pmid, "title": item["title"], "doi": item.get("doi"), "pmcid": pmcid, "flags": flags}


def cached(root, library, wanted):
    found, seen = defaultdict(dict), set()
    for path, sha in prior_pages(root, library):
        if sha in seen:
            continue
        page = json.loads(checked_file(path, sha))
        if "resultList" not in page:  # A cataloged search response may contain a provider error.
            continue
        items = page["resultList"]["result"]
        require(isinstance(items, list), "Malformed retained result list")
        seen.add(sha)
        for item in items:
            pmid = item.get("pmid")
            if item.get("source") == "MED" and pmid in wanted:
                row = projection(item)
                require(pmid not in found or sha not in found[pmid], "Repeated prior PMID within page")
                found[pmid][sha] = row
    return found, seen


def lite_page(directory, group, fetch):
    query = search_query(group)
    url = ENDPOINT + "?" + urlencode({"query": query, "resultType": "lite", "format": "json",
                                      "pageSize": len(group)})
    path = directory / (digest(url.encode()) + ".json")
    if path.exists() or not fetch:
        data = path.read_bytes()
    else:
        with urlopen(url, timeout=60) as stream:
            require(stream.status == 200 and stream.geturl() == url, "Unexpected Europe PMC response")
            data = stream.read()
    page = json.loads(data)
    require(page["request"]["resultType"].lower() == "lite" and
            page["request"]["pageSize"] == len(group), "Wrong result type or size")
    items = parse(page, group)
    parsed = {p: projection(item) for p, item in items.items()}
    publish(path, data, allow_identical=True)
    return parsed, {"file": path.name, "url": url, "sha256": digest(data),
                    "requested": group, "returned": sorted(items, key=int)}


def links(observation, index, aliases):
    doi = (observation["doi"] or "").strip().lower()
    literal = index.get(doi)
    historical = []
    if literal and literal["group"] == "historical_med_match":
        historical = [p["pmid"] for p in literal["pairs"]]
    elif literal and literal["group"] == "historical_med_exception":
        historical = [literal["exception"]["historical_pmid"]]
    return {
        "literal_doi": doi if literal else None,
        "literal_group": literal["group"] if literal else None,
        "historical_item_pmids": sorted(historical, key=int),
        "native_pmid_in_historical_item": observation["pmid"] in historical,
        "historical_same_pmid_doi_match": bool(literal and literal["group"] == "historical_med_match"
            and observation["pmid"] in historical),
        "substituted_work_for_literals": sorted(aliases.get(doi, [])),
    }


def report(pmids, originals, previous, new, index, pages, seen):
    aliases = defaultdict(list)
    for key, row in index.items():
        if row["work_doi"] != key and row["work_doi"]:
            aliases[row["work_doi"]].append(key)
    articles = {}
    for pmid in sorted(pmids, key=int):
        items = previous.get(pmid, {}) or new.get(pmid, {})
        sources = {sha: {**row, "bacdive": links(row, index, aliases)} for sha, row in items.items()}
        articles[pmid] = {"source": "prior" if pmid in previous else "queried",
                          "status": "RETURNED" if sources else "NOT_RETURNED", "observations": sources}
    selected = [{**row, "selected_native_pmids": [p for p in row["source_pmids"] if p in pmids]}
                for row in originals if any(p in pmids for p in row["source_pmids"])]
    return {"input_sha256": dict(PINS), "previous_response_count": len(seen), "requested_pages": pages,
            "articles": articles, "occurrences": selected,
            "counts": dict(Counter(a["source"] + "_" + a["status"] for a in articles.values())),
            "scientific_assessments_added": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    native = read_json(args.root, PINS["native"])
    wanted = {p for p, a in native["by_native_pmid"].items() if a["observed_text"] is False}
    require(len(wanted) == 1652 and PILOT in wanted, "Different native PMID cohort")
    original = native["occurrences"]
    require(any(r["ordinal"] == PILOT_ORDINAL and r["source_pmids"] == [PILOT] for r in original),
            "Pilot occurrence differs")
    by_pmid, seen = cached(args.root, args.library, wanted)
    missing = sorted(wanted - by_pmid.keys() - {PILOT}, key=int)
    require(PILOT not in by_pmid, "Pilot is already cached")
    if args.plan:
        print(f"{len(seen)} previous pages; {len(by_pmid)} eligible cached PMIDs; {1+len(missing)} requested")
        return
    directory = args.out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    index = read_json(args.root, PINS["index"])["rows"]
    fresh, pages = defaultdict(dict), []

    def fetch(group, online):
        items, proof = lite_page(directory, group, online)
        pages.append(proof)
        for pmid, row in items.items():
            fresh[pmid][proof["sha256"]] = row

    fetch([PILOT], args.fetch and not args.full)
    require(PILOT in fresh, "Pilot PMID not returned")
    pilot = report({PILOT}, original, by_pmid, fresh, index, list(pages), seen)
    pilot_bytes = gzip.compress(encoded(pilot), mtime=0)
    if args.full:
        confirm_saved_pilot(args.out / "pilot.json.gz", pilot_bytes)
        for start in range(0, len(missing), 100):
            if args.fetch:
                time.sleep(1)
            fetch(missing[start:start + 100], args.fetch)
        result = report(wanted, original, by_pmid, fresh, index, pages, seen)
        require(result["articles"][PILOT] == pilot["articles"][PILOT], "Pilot changed")
        publish(args.out / "full.json.gz", gzip.compress(encoded(result), mtime=0), allow_identical=True)
        print(result["counts"])
    else:
        publish(args.out / "pilot.json.gz", pilot_bytes, allow_identical=True)
        print(pilot["counts"])


if __name__ == "__main__":
    main()
