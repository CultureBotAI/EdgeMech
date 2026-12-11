"""Verify the three once-used citation titles on their own BacDive records (#321, 2026-12-11).

Read the complete retained title index and the frozen raw array. Return exact title
group sizes and native reference metadata together with same-record bibliography checks.
"""

import argparse
import gzip
import json
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_same_item_pmids_20261209 import items, pmid_fields, publish
from catalog_bacdive_dois_20261209 import doi_literals
from inventory_native_noid_titles_20261211 import bytes_for, classify
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

INDEX = "c127e18f40c76646a70528b757d8373a3d8f8623ef72f20777f09eb4f41b0745"
PILOT = "/2439/Reference/4"
METADATA = ("authors", "journal", "year", "doi/url", "title")


def format_key(title):
    return " ".join(unicodedata.normalize("NFC", title).casefold().split()).rstrip(".")


def groups(path):
    rows = json.loads(gzip.decompress(checked(path, INDEX)))
    counts = Counter()
    linked = Counter()
    first = {}
    for row in rows:
        if row["title_status"] != "text" or row["incidental_pmids"] or row["incidental_doi_keys"]:
            continue
        title = row["title"]
        counts[title] += 1
        linked[title] += bool(row["explicit_url_on_item"])
        first.setdefault(title, row)
    require(len(counts) == 28 and sum(counts.values()) == 128465, "Title census changed")
    summary = [{"title": k, "items": n, "with_url": linked[k], "first_pointer": first[k]["item"]}
               for k, n in sorted(counts.items())]
    singletons = {first[k]["item"]: first[k] for k, n in counts.items() if n == 1}
    require(len(singletons) == 3 and PILOT in singletons, "Singleton census differs")
    return summary, singletons


def bibliography_comparison(title, entries):
    comparisons = []
    total = 0
    for role, item, obj, fields in entries:
        if role != "bibliography_doi":
            continue
        total += 1
        candidate = obj.get("title")
        if not isinstance(candidate, str) or format_key(candidate) != format_key(title):
            continue
        pmids, _ = pmid_fields(obj, item)
        dois = set()
        for key in fields:
            if isinstance(obj.get(key), str):
                dois.update(t[3] for t in doi_literals(obj[key]))
        comparisons.append({"item": item, "title": candidate, "raw_title_equal": candidate == title,
                            "pmids": sorted(pmids), "doi_keys": sorted(dois)})
    return total, comparisons


def measure(raw, targets):
    by_index = defaultdict(list)
    for pointer, expected in targets.items():
        by_index[expected["record_index"]].append(pointer)
    result = {}
    for i, record in iter_records(raw):
        if i not in by_index:
            continue
        entries = list(items(record, i))
        for tag, pointer, obj, fields in entries:
            if pointer not in by_index[i]:
                continue
            state, current = classify(i, tag.removesuffix("_doi"), pointer, obj, fields)
            require(state == "neither" and bytes_for(current) == bytes_for(targets[pointer]),
                    "Native item differs from retained projection")
            count, matches = bibliography_comparison(obj["title"], entries)
            result[pointer] = {"record_index": i, "record_id": record["General"]["BacDive-ID"],
                               "item": pointer, "reference_number": obj["@id"], "native_item_keys": sorted(obj),
                               "native_metadata": {k: obj.get(k) for k in METADATA},
                               "bibliography_items_on_record": count, "bibliography_title_matches": matches}
    require(result.keys() == targets.keys(), "Missing native item")
    return result


def run(args):
    summary, selected = groups(args.index)
    if args.phase == "pilot":
        selected = {PILOT: selected[PILOT]}
    else:
        saved = json.loads((args.out / "singleton-pilot.json").read_bytes())
        require(saved.get("source") == RAW_SHA and saved.get("index") == INDEX
                and set(saved["details"]) == {PILOT}, "Real singleton pilot missing")
    result = measure(args.raw, selected)
    if args.phase == "full":
        require(bytes_for(result[PILOT]) == bytes_for(saved["details"][PILOT]),
                "Singleton pilot differs from full")
    report = {"source": RAW_SHA, "index": INDEX, "details": result}
    if args.phase == "full":
        report["title_groups"] = summary
    publish(args.out / ("singleton-" + args.phase + ".json"), bytes_for(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for name in ("raw", "index", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    run(parser.parse_args())
