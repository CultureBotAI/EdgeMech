"""Group URLs in previously indexed BacDive citation metadata (EdgeMech #321, 2026-12-11).

Reads only the pinned local source array and identifier-negative item projection.
Reports aggregate host/path syntax and the established three journal-item controls.
URLs are never followed. Query values, page content and strain information are omitted.
"""

import argparse
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_same_item_pmids_20261209 import items, publish
from inventory_native_noid_titles_20261211 import URL, bytes_for, strings
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

INDEX = "c127e18f40c76646a70528b757d8373a3d8f8623ef72f20777f09eb4f41b0745"
CONTROLS = {"/17293/Reference/4": "PMC167611", "/22736/Reference/2": "JB", "/2439/Reference/4": "AEM"}
PILOT = "/17293/Reference/4"
GENERIC = {"api", "article", "articles", "abstract", "archive", "catalog", "catalogue", "collection",
           "collections", "content", "database", "databases", "detail", "doi", "genome", "genomes",
           "html", "index", "journals", "literature", "pdf", "pmc", "project", "progress", "pubmed",
           "record", "records", "resource", "resources", "search", "strain", "strains", "taxonomy",
           "view", "web", "www", "wwwtax"}


def url_parts(token):
    """Preserve the observed hostname and literal path. No redirection or URL decoding."""
    absolute = "http://" + token if token.lower().startswith("www.") else token
    parts = urlsplit(absolute)
    require(parts.scheme.lower() in {"http", "https", "ftp"} and parts.hostname
            and not parts.username and not parts.password, "Unexpected citation URL authority")
    return parts.hostname.lower(), parts.path, bool(parts.query), bool(parts.fragment)


def path_class(path):
    components = []
    for part in path.strip("/").split("/"):
        if not part:
            continue
        stem, dot, suffix = part.lower().rpartition(".")
        if dot and suffix in {"asp", "aspx", "cgi", "htm", "html", "jsp", "php", "pdf"}:
            components.append((stem if stem in GENERIC else "{file}") + "." + suffix)
        elif part.lower() in GENERIC:
            components.append(part.lower())
        elif re.fullmatch(r"PMC[0-9]+", part, re.I):
            components.append("{pmcid}")
        elif part.isdigit():
            components.append("{number}")
        else:
            components.append("{segment}")
    return "/" + "/".join(components)


def group_sources(raw, selected, phase):
    groups = defaultdict(Counter)
    literal_urls = defaultdict(set)
    paths = defaultdict(set)
    titles = defaultdict(Counter)
    control_rows = {}
    total_items = Counter()
    visited = set()
    for index, record in iter_records(raw):
        if phase == "pilot" and index != 17293:
            continue
        for tag, pointer, obj, fields in items(record, index):
            if pointer not in selected:
                continue
            row = selected[pointer]
            require(tag == "reference_doi" and index == row["record_index"]
                    and obj.get("@id") == row["native_ref_id"] and obj.get("title") == row["title"],
                    "Native citation identity differs")
            kind = "known_article_title" if pointer in CONTROLS else row["title_status"]
            seen = set()
            obs = []
            for field, value in obj.items():
                for text in strings(value):
                    for token in URL.findall(text):
                        host, path, query, fragment = url_parts(token)
                        key = (kind, field, host, path_class(path))
                        paths[key].add(path)
                        groups[key]["url_mentions"] += 1
                        groups[key]["with_query"] += int(query)
                        groups[key]["with_fragment"] += int(fragment)
                        literal_urls[key].add(token)
                        seen.add(key)
                        if pointer in CONTROLS:
                            obs.append({"field": field, "host": host, "path": path})
            require(seen and pointer not in visited, "Missing URL or repeated item")
            for key in seen:
                groups[key]["items"] += 1
                if kind == "text":
                    titles[key][row["title"]] += 1
            total_items[kind] += 1
            visited.add(pointer)
            if pointer in CONTROLS:
                control_rows[pointer] = obs
    require(visited == selected.keys(), "Incomplete native URL census")
    summary = [{"cohort": kind, "field": field, "host": host, "path_class": path,
                "distinct_literal_urls": len(literal_urls[key]), "distinct_paths": len(paths[key]),
                "generic_title_item_counts": dict(titles[key]), **c}
               for key, c in sorted(groups.items()) for kind, field, host, path in [key]]
    return {"raw_sha256": RAW_SHA, "title_index_sha256": INDEX,
            "grouped_item_counts": dict(total_items), "controls": control_rows, "groups": summary}


def run(args):
    data = json.loads(gzip.decompress(checked(args.index, INDEX)))
    selected = {r["item"]: r for r in data if r["explicit_url_on_item"]}
    require(len(selected) == 159531 and CONTROLS.keys() <= selected.keys(), "Unexpected URL inventory")
    if args.phase == "pilot":
        selected = {PILOT: selected[PILOT]}
    else:
        saved = json.loads((args.out / "pilot.json").read_bytes())
        require(saved["title_index_sha256"] == INDEX and saved["raw_sha256"] == RAW_SHA
                and saved["grouped_item_counts"] == {"known_article_title": 1}
                and list(saved["controls"]) == [PILOT], "Missing real pilot")
    report = group_sources(args.raw, selected, args.phase)
    require(report["controls"][PILOT] == [{"field": "doi/url", "host": "www.ncbi.nlm.nih.gov",
            "path": "/pmc/articles/PMC167611/"}], "Prior PMC control differs")
    if args.phase == "full":
        require(report["controls"][PILOT] == saved["controls"][PILOT]
                and report["grouped_item_counts"] == {"known_article_title": 3, "text": 78810, "absent": 80718},
                "Earlier title strata or real control differ")
        require(all(r in report["groups"] for r in saved["groups"]), "Control URL group differs")
    publish(args.out / (args.phase + ".json"), bytes_for(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for name in ("raw", "index", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    run(parser.parse_args())
