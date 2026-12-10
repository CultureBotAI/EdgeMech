"""Check public Figshare metadata for #824's 43 unresolved article DOI keys.

Use the resource DOI filter; inspect individual repository metadata only. Preserve
work identity, version, rights and summary measurements separately from any listed
file and from publisher evidence. December 10, 2026.
"""

import argparse
import json
import time
from collections import Counter
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bacdive_exception_article_inventory_20261210 import (
    abstract_digest,
    encoded,
    title_key,
    visible,
)
from bacdive_private_report_20261210 import publish
from measure_bacdive_publisher_abstracts_20261210 import PRIOR as PRIOR_INDEX
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BASE = "https://api.figshare.com/v2/articles"
PRIOR = "3e6b1470c970e6791c99e85732a49dca8abf9cda3bdb4e95647c12afc868d6a8"
FIRST = "10.1099/00207713-48-4-1213"
SECOND = "10.1099/00207713-48-4-1171"
FIRST_SEARCH = "08fc68ca024d348063474fad9ec9e50223bb492a70bbc3adbf90a74f0fcccec3"
FIRST_RECORD = "e97b3dcd4ce3c30b19a5600230ccf0f51188929f9c795e836c30b09e72a5bd45"
FIRST_SUMMARY = "df17c23bd2f3ba3b4521a84ef32fadf11496d787e8e3668ff5cd2f5a186d754a"
SECOND_CONTROL = "202eedfcff5d9172b880bf47979610c12d130780998af59a811494e7930cf0e4"
PAGE = 10


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ProviderStop(Exception):
    """End online acquisition on a denial, failure or unexpected payload."""


def resource_query(doi, page):
    body = {"resource_doi": doi, "page_size": PAGE}
    if page != 1:
        body["page"] = page
    return json.dumps(body, separators=(",", ":")).encode()


def response(cache, name, url, data, fetch):
    path = cache / name
    if path.is_file():
        raw = path.read_bytes()
        return json.loads(raw), digest(raw)
    if not fetch:
        raise FileNotFoundError(path)
    time.sleep(1.2)
    request = Request(url, data=data, headers={"Accept": "application/json",
                      "Content-Type": "application/json", "User-Agent": "EdgeMech-citation-metadata/1.0"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as stream:
            if stream.status != 200 or stream.headers.get_content_type() != "application/json":
                raise ProviderStop("Unexpected response status or type")
            raw = stream.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ProviderStop("Metadata-size limit reached")
            parsed = json.loads(raw)
    except HTTPError as exc:
        raise ProviderStop(f"HTTP {exc.code}") from exc
    except (HTTPException, URLError, TimeoutError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProviderStop(type(exc).__name__) from exc
    publish(path, raw, allow_identical=True)
    return parsed, digest(raw)


def measurement(doi, titles, item):
    require(item.get("resource_doi", "").lower() == doi and item.get("is_public") is True
            and item["status"] == "public" and type(item["version"]) is int
            and item["version"] > 0 and isinstance(item["files"], list), "Wrong item identity or extent")
    match = title_key(item["title"]) in {title_key(title) for title in titles}
    article = item["defined_type_name"] in {"journal contribution", "journal article"}
    raw = item.get("description") or ""
    plain = visible(raw)
    substantive = (match and article and abstract_digest(plain) and len(plain.split()) >= 8
                   and title_key(plain) != title_key(item["title"]))
    return {"item_id": item["id"], "item_doi": item.get("doi") or None,
            "resource_doi": item["resource_doi"], "item_title": item["title"],
            "title_matches_work": match, "article_item_type": article,
            "item_type": item["defined_type_name"], "item_version": item["version"],
            "repository_url": item["url_public_html"], "metadata_only": item["is_metadata_record"],
            "repository_file_count": len(item["files"]), "license": item["license"], "modified": item["modified_date"],
            "description_characters": len(raw) if substantive else None,
            "description_sha256": digest(raw.encode()) if substantive else None}


def corroborate_colwellia(item, case, index, raw):
    """A finite bibliographic check of a terminal notation variant, limited to this work."""
    require(item["item_id"] == raw["id"] == 22834838
            and case["literal_doi"] == index["work"] == index["source"]["doi"] == raw["resource_doi"] == SECOND
            and index["source"]["exact_doi"] and raw["version"] == 1, "Unexpected Colwellia source")
    titles = [case["registry_titles"][0], index["source"]["title"], raw["title"]]
    split = [t.rsplit("(", 1) for t in titles]
    require(all(len(parts) == 2 for parts in split)
            and len({title_key(parts[0]) for parts in split}) == 1
            and [title_key(parts[1]) for parts in split] == ["2263", "22ω63", "226omega3"],
            "Title difference extends beyond the three known final notations")
    fields = {f["name"]: f["value"] for f in raw["custom_fields"]}
    require(fields["Volume"] == "48" and fields["Pagination"] == "1171-1180"
            and fields["Publication title"] == "International Journal of Systematic Bacteriology"
            and raw["timeline"]["publisherPublication"].startswith("1998-")
            and raw["authors"][0]["full_name"] == "John Bowman"
            and raw["references"] == ["https://doi.org/" + SECOND],
            "Repository citation fields changed")
    evidence = measurement(SECOND, [raw["title"]], raw)
    require(evidence["article_item_type"] and evidence["description_sha256"], "Missing repository summary")
    return {"doi": SECOND, "item_id": raw["id"], "item_version": raw["version"],
            "basis": "exact resource DOI and matching title through the final notation; separate index title and repository citation",
            "literal_title_match": False, "citations": {"registry_title": titles[0], "index_title": titles[1],
            "repository_title": titles[2], "volume": fields["Volume"], "pages": fields["Pagination"],
            "journal": fields["Publication title"], "year": 1998},
            "index_receipt_sha256": index["source"]["receipt_sha256"],
            "repository_receipt_sha256": item["response_sha256"],
            "description_sha256": evidence["description_sha256"], "description_characters": evidence["description_characters"]}


def resource_relations(raw, doi):
    """Retain every typed DOI relation the repository item declares to the selected work."""
    return [{"identifier": relation["identifier"], "identifier_type": relation["identifier_type"],
             "relation": relation["relation"], "link": relation.get("link")}
            for relation in raw["related_materials"] if relation["identifier_type"].upper() == "DOI"
            and relation["identifier"].lower() == doi]


def check_case(doi, case, cache, fetch):
    page = 1
    pages, items, ids = [], [], set()
    while True:
        payload = resource_query(doi, page)
        hits, sha = response(cache, f"search-{digest(payload)}.json", BASE + "/search", payload, fetch)
        require(isinstance(hits, list) and len(hits) <= PAGE, "Unexpected resource search response")
        pages.append(sha)
        for hit in hits:
            number = hit["id"]
            require(type(number) is int and number > 0 and number not in ids
                    and hit["resource_doi"].lower() == doi, "Wrong or duplicate resource hit")
            ids.add(number)
            raw, record_sha = response(cache, f"item-{number}.json", f"{BASE}/{number}", None, fetch)
            require(raw["id"] == number, "Search/detail ID mismatch")
            items.append({**measurement(doi, case["registry_titles"], raw), "response_sha256": record_sha})
        if len(hits) < PAGE:
            break
        page += 1
    if any(it["description_sha256"] for it in items):
        status = "matched_article_repository_summary"
    elif items:
        status = "linked_repository_items_without_verified_article_summary"
    else:
        status = "no_exact_resource_doi_hit"
    return {"status": status, "search_response_sha256": pages, "items": items}


def run(cases, directory, phase, fetch):
    cache = directory / "responses"
    results = {}
    stop = directory / "provider-stop.json"
    selected = [FIRST] + ([SECOND] if phase != "first" else [])
    if phase == "full":
        selected.extend(sorted(cases.keys() - set(selected)))
    for doi in selected:
        if stop.is_file():
            stopped = json.loads(stop.read_bytes())
            if stopped["doi"] == doi:
                results[doi] = {"status": "provider_request_failed", "failure": stopped}
                break
        online = fetch and doi != FIRST and (doi != SECOND or phase == "second")
        try:
            observation = check_case(doi, cases[doi], cache, online)
        except ProviderStop as exc:
            failed = {"doi": doi, "reason": str(exc), "utc": datetime.now(timezone.utc).isoformat()}
            publish(stop, encoded(failed))
            results[doi] = {"status": "provider_request_failed", "failure": failed}
            break
        if doi == FIRST:
            require(observation["search_response_sha256"] == [FIRST_SEARCH]
                    and len(observation["items"]) == 1 and observation["items"][0]["response_sha256"] == FIRST_RECORD
                    and observation["items"][0]["description_sha256"] == FIRST_SUMMARY,
                    "Original institutional control differs")
        if doi == SECOND:
            require(digest(encoded(observation)) == SECOND_CONTROL,
                    "Live control did not reproduce its measured search and item identity")
        if doi in {FIRST, SECOND}:
            checkpoint = directory / ("first-control.json" if doi == FIRST else "second-control.json")
            if (doi == FIRST and phase == "first") or (doi == SECOND and phase == "second"):
                publish(checkpoint, encoded(observation), allow_identical=True)
            else:
                require(json.loads(checkpoint.read_bytes()) == observation, "Saved control differs from source")
        results[doi] = observation
    for doi in selected:
        results.setdefault(doi, {"status": "unqueried_after_provider_stop"})
    rows = {doi: {"literal_doi": doi, "historical_pmid": cases[doi]["historical_pmid"],
                  "registry_titles": cases[doi]["registry_titles"], "typed_mentions": cases[doi]["typed_mentions"],
                  "record_local_field_mentions": cases[doi]["record_local_field_mentions"],
                  "secondary_index_state": cases[doi]["secondary_index_state"],
                  "publisher_status": cases[doi]["publisher_status"], **result} for doi, result in results.items()}
    return {"prior_report_sha256": PRIOR, "endpoint": BASE + "/search", "lookup_field": "resource_doi",
            "phase": phase, "rows": rows, "counts": dict(Counter(row["status"] for row in rows.values())),
            "article_files_downloaded": 0, "scientific_assessments_added": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", required=True, type=Path)
    parser.add_argument("--index", type=Path, help="Pinned #820 report for the post-acquisition title check")
    parser.add_argument("--original-control", type=Path, required=True)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--phase", choices=["first", "second", "full", "final"], required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    cases = {d: row for d, row in json.loads(checked_file(args.prior, PRIOR))["rows"].items()
             if row["publisher_status"] == "publisher_abstract_availability_unresolved"}
    require(len(cases) == 43 and FIRST in cases and SECOND in cases, "Unexpected residual cohort")
    cache = args.directory / "responses"
    cache.mkdir(mode=0o700, exist_ok=True)
    for source, dest, sha in [
            ("figshare-resource.json", f"search-{digest(resource_query(FIRST, 1))}.json", FIRST_SEARCH),
            ("figshare-item-22834841.json", "item-22834841.json", FIRST_RECORD)]:
        publish(cache / dest, checked_file(args.original_control / source, sha), allow_identical=True)
    if args.phase == "final":
        require(not args.fetch and args.index is not None, "Final source reconciliation must run offline")
        report = run(cases, args.directory, "full", False)
        require(json.loads((args.directory / "full.json").read_bytes()) == report,
                "Frozen full acquisition differs from the offline replay")
        case = cases[SECOND]
        strict = report["rows"][SECOND]
        require(len(strict["items"]) == 1 and strict["status"] == "linked_repository_items_without_verified_article_summary",
                "Unexpected pre-reconciliation result for the control")
        item = strict["items"][0]
        raw = json.loads(checked_file(cache / "item-22834838.json", item["response_sha256"]))
        index = json.loads(checked_file(args.index, PRIOR_INDEX))["rows"][SECOND]
        comparison = corroborate_colwellia(item, case, index, raw)
        strict["title_variant_evidence"] = comparison
        strict["status"] = "corroborated_title_variant_repository_summary"
        for doi, row in report["rows"].items():
            for observation in row.get("items", []):
                raw = json.loads(checked_file(cache / f"item-{observation['item_id']}.json",
                                              observation["response_sha256"]))
                observation["typed_relations_to_resource_doi"] = resource_relations(raw, doi)
        report.update(phase="final-v2", previous_index_sha256=PRIOR_INDEX,
                      counts=dict(Counter(r["status"] for r in report["rows"].values())))
    else:
        report = run(cases, args.directory, args.phase, args.fetch)
    publish(args.directory / (report["phase"] + ".json"), encoded(report), allow_identical=True)
    print(report["counts"])


if __name__ == "__main__":
    main()
