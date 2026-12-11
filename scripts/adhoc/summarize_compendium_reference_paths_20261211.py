"""Summarize numbered-reference bibliographic metadata and PDF link reuse, 2026-12-11.

EdgeMech #321. Inputs are the pinned no-identifier title index and raw BacDive
array. Emit aggregate citation fields and anonymous link counts only, offline.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_same_item_pmids_20261209 import publish
from group_noid_citation_urls_20261211 import INDEX, path_class, url_parts
from inventory_native_noid_titles_20261211 import URL, bytes_for, strings
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries, require

PILOT = "/1623/Reference/1"
PILOT_SHA = "0b31892bf9d6362df18b7f5c98ad9373dfcdafb82f5605d17098fb62ee6e7284"
TITLES = {"Compendium of Actinobacteria" + sep + "HZI-Helmholtz-Centre for Infection Research, Braunschweig"
          for sep in (". ", " . ")}
BIB_FIELDS = {"title", "author", "authors", "editor", "editors", "publisher", "journal", "year", "volume",
              "edition", "isbn", "doi", "pubmed", "pages", "issue"}


def observe(item, row):
    require(row["role"] == "reference" and row["title"] in TITLES and item.get("title") == row["title"]
            and item.get("@id") == row["native_ref_id"] and not row["incidental_doi_keys"]
            and not row["incidental_pmids"], "Numbered-reference identity or item identifiers differ")
    cell = item.get("doi/url")
    tokens = [token for value in strings(cell) for token in URL.findall(value)]
    require(len(tokens) == int(row["explicit_url_on_item"]), "Unexpected URL multiplicity")
    fields = {key: str(value) for key, value in item.items()
              if key.lower() in BIB_FIELDS and isinstance(value, (str, int)) and str(value).strip()}
    token = tokens[0] if tokens else None
    if token:
        host, path, query, fragment = url_parts(token)
        require(host in {"www.dsmz.de", "cdn.dsmz.de"} and path.lower().endswith(".pdf")
                and not query and not fragment, "Unrecognized compendium URL shape")
        cell_kind = "linked"
    elif "doi/url" not in item:
        cell_kind = "absent"
    elif cell is None:
        cell_kind = "null"
    elif isinstance(cell, str) and not cell.strip():
        cell_kind = "blank_string"
    else:
        cell_kind = "other_without_url"
    return {"fields": fields, "keys": sorted(item), "url": token,
            "cell_kind": cell_kind, "native_ref_id": item["@id"]}


def summarize(observations):
    hosts = defaultdict(list)
    fields = defaultdict(Counter)
    present = Counter()
    for row in observations:
        present.update(row["keys"])
        for key, value in row["fields"].items():
            fields[key][value] += 1
        if row["url"]:
            hosts[url_parts(row["url"])[0]].append(row["url"])
    names = Counter()
    paths = set()
    links = set()
    by_host = {}
    for host, urls in sorted(hosts.items()):
        hostpaths = [url_parts(token)[1] for token in urls]
        basenames = {path.rsplit("/", 1)[-1] for path in hostpaths}
        names.update(basenames)
        paths.update(hostpaths)
        links.update(urls)
        numeric_stems = sum(bool(re.fullmatch(r"[0-9]+\.[pP][dD][fF]", name)) for name in basenames)
        by_host[host] = {"items": len(urls), "distinct_urls": len(set(urls)),
                         "distinct_paths": len(set(hostpaths)), "distinct_filenames": len(basenames),
                         "filenames_with_numeric_stem": numeric_stems,
                         "distinct_directories": len({path.rsplit("/", 1)[0] for path in hostpaths}),
                         "path_classes": dict(Counter(map(path_class, hostpaths))),
                         "schemes": dict(Counter(urlsplit(url).scheme.lower() for url in urls))}
    linked = sum(len(urls) for urls in hosts.values())
    return {"numbered_items": len(observations),
            "distinct_native_reference_ids": len({row["native_ref_id"] for row in observations}),
            "url_cell_kinds": dict(Counter(row["cell_kind"] for row in observations)),
            "with_url": linked, "without_url": len(observations) - linked,
            "distinct_urls": len(links), "distinct_paths": len(paths), "distinct_literal_filenames": len(names),
            "literal_filenames_on_multiple_hosts": sum(n > 1 for n in names.values()), "hosts": by_host,
            "source_key_counts": dict(present), "bibliographic_value_counts": dict(fields)}


def run(args):
    full = args.phase == "full"
    if full:
        require(args.pilot_sha == PILOT_SHA, "Unexpected saved pilot digest")
        saved = checked(args.out / "pilot.json", PILOT_SHA)
    index = json.loads(gzip.decompress(checked(args.index, INDEX)))
    selected = {row["item"]: row for row in index if row["title"] in TITLES}
    require(len(selected) == 1593 and PILOT in selected, "Unexpected compendium title cohort")
    if not full:
        selected = {PILOT: selected[PILOT]}
    indices = {row["record_index"] for row in selected.values()}
    observed = {}
    for i, record in iter_records(args.raw):
        if i in indices:
            for pointer, item in nested_entries(record, "Reference", f"/{i}"):
                if pointer in selected:
                    require(pointer not in observed and selected[pointer]["record_index"] == i, "Repeated citation")
                    observed[pointer] = observe(item, selected[pointer])
    require(observed.keys() == selected.keys(), "Incomplete compendium reference projection")
    control = observed[PILOT]
    base = {"raw_sha256": RAW_SHA, "title_index_sha256": INDEX,
            "pilot_pointer": PILOT, "pilot_literal_url_sha256": hashlib.sha256(control["url"].encode()).hexdigest()}
    pilot = bytes_for({**base, "summary": summarize([control])})
    if full:
        require(pilot == saved, "Full cohort fails to reproduce saved pilot")
    result = bytes_for({**base, "summary": summarize(list(observed.values()))}) if full else pilot
    publish(args.out / (args.phase + ".json"), result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("index", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot-sha")
    args = parser.parse_args()
    if (args.phase == "full") != bool(args.pilot_sha):
        parser.error("Supply --pilot-sha exactly for a full replay")
    run(args)
