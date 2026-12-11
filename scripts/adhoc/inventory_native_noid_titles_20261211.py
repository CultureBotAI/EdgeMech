"""Inventory titles and reference locators on native citation items, EdgeMech #321, 2026-12-11.

Inputs are the pinned BacDive array and the four-state item-presence report. Write
a private compressed item index and a summary. Restrict each item to its own metadata.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from bacdive_same_item_pmids_20261209 import items, pmid_fields, present, publish
from catalog_bacdive_dois_20261209 import doi_literals
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes, require
from lookup_release_bacdive_citations_20261209 import checked
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

PRESENCE = "c41117db87c410dd069c32c9592100db758f14e58acb7b792804a306a4f17d26"
PILOT = "/1/Reference/2"
URL = re.compile(r"(?:https?://|ftp://|www\.)[^\s<>]+", re.I)
WEB_TOKEN = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.|(?<![\w./:@-])(?:pubmed\.)?ncbi\.nlm\.nih\.gov/)"
    r"[^\s<>]+", re.ASCII | re.I
)
PMID_LABEL = re.compile(r"\bpmid\s*:\s*([1-9][0-9]*)\b", re.I | re.ASCII)


def bytes_for(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from strings(child)


def incidental_pmids(text):
    hits = set()
    for token in WEB_TOKEN.finditer(text):
        url = token[0].rstrip(".,;:!)]}'\"")
        try:
            parts = urlsplit(url if "://" in url else "https://" + url)
            host = parts.hostname
        except ValueError:
            continue
        if parts.scheme.lower() not in {"http", "https"}:
            continue
        if host == "pubmed.ncbi.nlm.nih.gov":
            match = re.fullmatch(r"/([1-9][0-9]*)/?", parts.path)
        elif host in {"www.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov"}:
            match = re.fullmatch(r"/pubmed/([1-9][0-9]*)/?", parts.path)
        else:
            continue
        if match:
            hits.add(match[1])
    return hits.union(PMID_LABEL.findall(WEB_TOKEN.sub(" ", text)))


def classify(record_index, role, pointer, obj, doi_fields):
    pmids, invalid = pmid_fields(obj, pointer)
    typed = set()
    for field in doi_fields:
        val = obj.get(field)
        require(val is None or isinstance(val, str), "Unknown typed DOI data shape")
        if val:
            typed.update(token[3] for token in doi_literals(val))
    state = "both" if pmids and typed else "pmid_only" if pmids else "doi_only" if typed else "neither"
    if state != "neither":
        return state, None
    values = list(strings(obj))
    extra_dois = sorted({tok[3] for value in values for tok in doi_literals(value)})
    extra_pmids = sorted({pmid for value in values for pmid in incidental_pmids(value)})
    title = obj.get("title")
    require(title is None or isinstance(title, str), "Unexpected title value type")
    title_status = "absent"
    if isinstance(title, str) and title.strip():
        if not present(title):
            title_status = "placeholder"
        elif URL.fullmatch(title.strip()):
            title_status = "url_in_title"
        else:
            title_status = "text"
    url_present = any(URL.search(value) for value in values)
    row = {"record_index": record_index, "item": pointer, "role": role,
           "native_ref_id": obj.get("@id"), "title_status": title_status,
           "title": title, "explicit_url_on_item": url_present,
           "incidental_doi_keys": extra_dois, "incidental_pmids": extra_pmids,
           "invalid_native_pmid_fields": invalid}
    return state, row


def run(raw, presence, out, phase):
    old = json.loads(checked(presence, PRESENCE))
    require(old["raw_sha256"] == RAW_SHA and old["phase"] == "full", "Source snapshot differs")
    control = None
    if phase == "full":
        saved = json.loads(gzip.decompress((out / "pilot.json.gz").read_bytes()))
        require(len(saved) == 1 and saved[0]["item"] == PILOT and saved[0]["title_status"] == "text",
                "Saved one-item control missing")
        control = saved[0]
    rows, states, classes, titles = [], Counter(), Counter(), set()
    record_count = versions = 0
    for index, record in iter_records(raw):
        record_count += 1
        if phase == "pilot" and index != 1:
            continue
        version = record["General"].get("doi")
        versions += int(isinstance(version, str) and any(doi_literals(version)))
        for tag, pointer, obj, fields in items(record, index):
            if phase == "pilot" and pointer != PILOT:
                continue
            role = tag.removesuffix("_doi")
            state, row = classify(index, role, pointer, obj, fields)
            states[role, state] += 1
            if row is None:
                continue
            rows.append(row)
            disposition = "incidental_identifier" if row["incidental_doi_keys"] or row["incidental_pmids"] else "no_recognized_id"
            link = "url_present" if row["explicit_url_on_item"] else "no_url"
            classes[role, disposition, row["title_status"], link] += 1
            if disposition == "no_recognized_id" and row["title_status"] == "text":
                titles.add(row["title"])
    require(record_count == 99392, "Source array incomplete")
    pilot = [row for row in rows if row["item"] == PILOT]
    require(len(pilot) == 1 and pilot[0]["title_status"] == "text" and not pilot[0]["incidental_pmids"]
            and not pilot[0]["incidental_doi_keys"] and pilot[0]["explicit_url_on_item"],
            "Native control lacks expected title/identifier/URL shape")
    counts = {role: {state: states[role, state] for state in ("both", "doi_only", "pmid_only", "neither")}
              for role in ("reference", "bibliography")}
    if phase == "full":
        require(counts == old["identifier_presence_by_item_role"] and versions == record_count
                and len({row["item"] for row in rows}) == len(rows), "Full population differs")
        require(control == pilot[0], "Saved pilot differs from full")
    payload = gzip_bytes(bytes_for(rows))
    publish(out / (phase + ".json.gz"), payload)
    report = {"raw_sha256": RAW_SHA, "presence_sha256": PRESENCE, "source_record_count": record_count,
              "record_version_doi_count_in_scope": versions, "typed_states": counts, "rows": len(rows),
              "index_sha256": hashlib.sha256(payload).hexdigest(), "distinct_exact_text_titles_no_recognized_id": len(titles),
              "classes": [{"role": k[0], "identifier_status": k[1], "title_status": k[2],
                           "url_status": k[3], "items": v} for k, v in sorted(classes.items())]}
    publish(out / (phase + "-summary.json"), bytes_for(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    for arg in ("raw", "presence", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    run(args.raw, args.presence, args.out, args.phase)
