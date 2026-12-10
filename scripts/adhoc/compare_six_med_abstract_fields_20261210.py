"""Compare six exact, previously measured MED records with sparse Crossref metadata.

December 10, 2026. Reopen each original CORE result; report the abstract field
shape, length, and hash. Check retained library records and the corresponding
publisher-deposited bibliographic record. Keep all source files private.
"""

import argparse
import json
import time
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from field_med_abstract_access_20261210 import read_json, records
from measure_bacdive_residual_med_abstracts_20261210 import ArticleText
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

DIRECTORY = "bacdive-residual-med-abstracts-20261210"
FULL = (
    DIRECTORY + "/full.json.gz",
    "e68126fb702f302b371b093667691a1cc44bef8df35ecc42e64e3286e029f7a6",
)
HOLDINGS = (
    "library-bacdive-availability-2100-20261210/bound-full.json",
    "0c84f46b40373b046e39303c64fde09830d78503178d2c1fedf1ef2b72e8637f",
)
STOCK = (
    "six-med-abstract-field-20261210/m1-catalog.json",
    "c1e84526f7912fa95af7a1af230b6909c7d0ed17bcac5831f4327c63436abba6",
)
PILOT = "10.1099/ijsem.0.005280"
ENDPOINT = "https://api.crossref.org/works"


def plain(value):
    parser = ArticleText()
    parser.feed(value)
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def words(value):
    return "".join(c for c in unicodedata.normalize("NFKC", plain(value)).casefold() if c.isalnum())


def abstract_shape(item, field):
    raw = item.get(field)
    rendered = None
    if field not in item:
        state = "ABSENT"
    elif raw is None:
        state = "NULL"
    else:
        require(isinstance(raw, str), "Expected a scalar abstract field")
        rendered = plain(raw)
        if not raw:
            state = "EMPTY"
        elif not rendered:
            state = "MARKUP_OR_WHITESPACE"
        elif words(rendered) in {
            "abstract",
            "summary",
            "noabstractavailable",
            "noabstract",
            "notavailable",
            "na",
            "none",
        }:
            state = "PLACEHOLDER"
        else:
            state = "TEXT"
    return {
        "field_state": state,
        "raw_characters": None if raw is None else len(raw),
        "raw_sha256": None if raw is None else digest(raw.encode()),
        "plain_characters": None if rendered is None else len(rendered),
    }


def registry(out, doi, fetch):
    address = (
        ENDPOINT
        + "?"
        + urlencode({"filter": "doi:" + doi, "select": "DOI,title,abstract", "rows": 1})
    )
    path = out / (digest(address.encode()) + ".json")
    if path.exists():
        raw = path.read_bytes()
    else:
        require(fetch, "Missing saved registry response")
        with urlopen(address, timeout=60) as response:
            require(
                response.status == 200 and response.geturl().split("?")[0] == ENDPOINT,
                "Changed registry endpoint",
            )
            raw = response.read()
    page = json.loads(raw)
    require(
        page["status"] == "ok" and page["message-type"] == "work-list", "Wrong registry response"
    )
    body = page["message"]
    items = body["items"]
    require(
        isinstance(items, list)
        and type(body["total-results"]) is int
        and len(items) == body["total-results"]
        and len(items) <= 1,
        "Unexpected registry result set",
    )
    if items:
        require(items[0]["DOI"].casefold() == doi, "Wrong returned DOI")
    publish(path, raw, allow_identical=True)
    return items, {
        "request_url": address,
        "response_sha256": digest(raw),
        "response_file": path.name,
    }


def corresponding_state(publication):
    if publication is None:
        return "NO_WORK"
    if not publication["normalized_title_match"]:
        return "TITLE_DIFFERS"
    return publication["field_state"]


def compare(root, out, full, fetch):
    result = read_json(root, FULL)
    enrolled = [r for r in result["rows"] if r["status"] == "EXACT_NO_ABSTRACT"]
    require(
        len({r["doi"] for r in enrolled}) == len(enrolled) == 6
        and PILOT in {r["doi"] for r in enrolled},
        "Unexpected residual records",
    )
    pages = {p["sha256"]: p["response_file"] for p in result["pages"]}
    h21 = read_json(root, HOLDINGS)["resources"]
    catalog = read_json(root, STOCK)
    directory = out / "responses"
    directory.mkdir(mode=0o700, exist_ok=True)
    rows = []
    for row in sorted(enrolled, key=lambda r: (r["doi"] != PILOT, r["doi"])):
        doi, pmid, sha = row["doi"], row["pmid"], row["core_response_sha256"]
        if not full and doi != PILOT:
            continue
        _, items = records(checked_file(root / DIRECTORY / "responses" / pages[sha], sha))
        (item,) = [
            i
            for i in items
            if i.get("pmid") == i["id"] == pmid
            and i["source"] == "MED"
            and i["doi"].casefold() == doi
        ]
        require(item["title"] == row["indexed_title"] == row["lite_title"], "Source title differs")
        core = abstract_shape(item, "abstractText")
        require(
            core["field_state"] != "TEXT",
            "CORE abstract text found after previous negative finding",
        )
        if rows and fetch:
            time.sleep(1)
        works, proof = registry(directory, doi, fetch)
        publication = None
        if works:
            (title,) = works[0]["title"]
            publication = {
                "title": title,
                "normalized_title_match": words(title) == words(item["title"]),
                **abstract_shape(works[0], "abstract"),
            }
        candidates = {"doi:" + doi, "pmid:" + pmid}
        stock = [
            {"record_sha256": k, "object_sha256": v["object_sha256"], "kind": v["kind"]}
            for k, v in catalog.items()
            if candidates.intersection(v["identifiers"])
        ]
        rows.append(
            {
                "doi": doi,
                "pmid": pmid,
                "core_title": item["title"],
                "core": core,
                "core_response_sha256": sha,
                "crossref": publication,
                "registry_proof": proof,
                "pmcid": item.get("pmcid"),
                "m1_current": stock,
                "dated_holdings": h21.get(doi, {"m1": [], "m5": []}),
            }
        )
    return {
        "rows": rows,
        "input_sha256": dict((p, s) for p, s in (FULL, HOLDINGS, STOCK)),
        "core_fields": dict(Counter(r["core"]["field_state"] for r in rows)),
        "registry_fields": dict(Counter(corresponding_state(r["crossref"]) for r in rows)),
        "new_scientific_assessments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--full", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    if args.full:
        previous = (args.out / "pilot.json").read_bytes()
        one = compare(args.root, args.out, False, False)
        require(
            encoded(one) == previous and corresponding_state(one["rows"][0]["crossref"]) == "TEXT",
            "Pilot failed its offline identity check",
        )
    data = compare(args.root, args.out, args.full, args.fetch)
    if args.full:
        require(one["rows"][0] == data["rows"][0], "Pilot changed during expansion")
    blob = encoded(data)
    publish(args.out / ("full.json" if args.full else "pilot.json"), blob, allow_identical=True)
    print(digest(blob), data["core_fields"], data["registry_fields"])


if __name__ == "__main__":
    main()
