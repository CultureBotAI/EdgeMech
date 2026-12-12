"""Compare v10 unresolved bibliography with archived NCBI Taxonomy citations, #321, 2026-12-12.

Inputs: frozen native items, PubMed ESummary archive, MED control and NCBI taxdump.
Output: private citation-row locators and separate identifier/title witnesses. Offline only.
"""

import argparse
import csv
import gzip
import io
import json
import re
import tarfile
import zipfile
from collections import defaultdict
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

ITEMS = "portable-journal-issue-v10-20261212/item-attributions-v10.tsv.gz"
SUMMARIES = "bacdive-med-1085-pubmed-esummary-20261211/ncbi-pubmed-esummary-responses.zip"
CONTROL_PAGE = (
    "bacdive-residual-med-abstracts-20261210/responses/"
    "3bf43b931f87fbc5cc1b86252efeb7914dd4c5fcdee61b7a0636c9ef28fc1742.json"
)
PINS = {
    ITEMS: "30d14d7384c51489d3f0f48294e2161708b389304950807f7d8e508ed163bc29",
    SUMMARIES: "d68c94fb5f26c27277e65490fc308132a17f91be0c09973c08eb10cdcb4d7a24",
    CONTROL_PAGE: "e60f8dc682eec0687082b3ac0087cdb45d84f37a6e4583a1732c7e375a0bb737",
    "taxdump.tar.gz": "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1",
    "citations.dmp": "483ec9a0fd096a684f4d05ea45e619898f4fd47655d5ad4e1b35563455be373b",
}
PILOT_SHA = "7340c29d70ad550a96ec49802c58b61a21dd053e57cac251f9e52833028998cf"
CONTROL_ID = "2111872"
DOI = "10.1111/j.1348-0421.1990.tb00996.x"
PREFIX = re.compile(r"10\.[0-9]{4,}/")
SEPARATOR = re.compile(r"[\W_]+", re.UNICODE)


def checked(data, sha):
    if digest(data) != sha:
        raise ValueError("Input digest differs")
    return data


def title_key(value):
    words = SEPARATOR.sub(" ", value.lower()).strip()
    return f" {words} " if words else ""


def targets(root):
    positions = defaultdict(list)
    items = gzip.decompress(checked((root / ITEMS).read_bytes(), PINS[ITEMS])).decode()
    for row in csv.DictReader(io.StringIO(items), delimiter="\t"):
        if not row["v10_confirmed_doi"]:
            positions[row["pmid"]].append([row["record_pointer"], row["item_pointer"]])
    if (
        len(positions) != 1012
        or sum(map(len, positions.values())) != 1223
        or CONTROL_ID in positions
    ):
        raise ValueError("Native unresolved population differs")

    names = defaultdict(set)
    with zipfile.ZipFile(
        io.BytesIO(checked((root / SUMMARIES).read_bytes(), PINS[SUMMARIES]))
    ) as z:
        for member in z.namelist():
            if not member.startswith("responses/"):
                continue
            page = json.loads(z.read(member))["result"]
            for uid in set(page["uids"]) & positions.keys():
                entry = page[uid]
                ids = [i["value"] for i in entry["articleids"] if i["idtype"] == "pubmed"]
                if entry["uid"] != uid or ids != [uid]:
                    raise ValueError("PubMed identifier differs")
                for field in ("title", "vernaculartitle"):
                    if value := title_key(entry[field]):
                        names[uid].add((field, value))
    if names.keys() != positions.keys():
        raise ValueError("Missing target title")
    return positions, names


def search(lines, ids, names):
    numeric, title = [], []
    total = eligible = 0
    for total, raw in enumerate(lines, 1):
        citation, _, pubmed, medline, url, text, _ = raw.decode().rstrip("\n").split("\t|\t")
        prefix = bool(PREFIX.search(text))
        has_locator = bool(PREFIX.search(url)) or prefix
        eligible += has_locator
        key = title_key(text) if has_locator else ""
        title_hits = (
            [(uid, field) for uid, field, name in names if key and name in key] if key else []
        )
        matching_ids = sorted({pubmed, medline} & ids)
        if not matching_ids and not title_hits:
            continue
        row = dict(
            line=total,
            line_sha256=digest(raw),
            citation_id=citation,
            pubmed_id=pubmed,
            medline_id=medline,
            citation_url=url,
            citation_text_contains_doi_prefix=prefix,
        )
        numeric.extend(dict(row, pmid=uid) for uid in matching_ids)
        title.extend(dict(row, pmid=uid, title_field=field) for uid, field in sorted(title_hits))
    return dict(citation_count=total, doi_prefix_rows=eligible, numeric=numeric, titles=title)


def measure(root, taxdump, pilot):
    page = json.loads(checked((root / CONTROL_PAGE).read_bytes(), PINS[CONTROL_PAGE]))
    (control,) = [
        e
        for e in page["resultList"]["result"]
        if e["source"] == "MED" and e["id"] == e["pmid"] == CONTROL_ID and e["doi"] == DOI
    ]
    control_name = title_key(control["title"])
    if not control_name:
        raise ValueError("Empty control title")
    positions, names = ({}, {}) if pilot else targets(root)
    names = [(uid, field, name) for uid, entries in names.items() for field, name in entries]
    packed = checked(taxdump.read_bytes(), PINS["taxdump.tar.gz"])
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        data = checked(archive.extractfile("citations.dmp").read(), PINS["citations.dmp"])
    report = search(
        io.BytesIO(data),
        set(positions) | {CONTROL_ID},
        [*names, (CONTROL_ID, "title", control_name)],
    )
    (numeric,) = [row for row in report["numeric"] if row["pmid"] == CONTROL_ID]
    (title,) = [row for row in report["titles"] if row["pmid"] == CONTROL_ID]
    if numeric != {k: v for k, v in title.items() if k != "title_field"} or (
        numeric["line"],
        numeric["citation_id"],
        numeric["pubmed_id"],
        numeric["medline_id"],
        numeric["citation_url"],
    ) != (2, "8", "0", CONTROL_ID, "https://doi.org/" + DOI):
        raise ValueError("Control source occurrence differs")
    control_result = dict(
        control=numeric,
        title=title,
        med_response_sha256=PINS[CONTROL_PAGE],
        taxonomy_sha256=PINS["citations.dmp"],
        citation_count=report["citation_count"],
        doi_prefix_rows=report["doi_prefix_rows"],
    )
    if pilot:
        return control_result
    for key in ("numeric", "titles"):
        report[key] = [
            dict(r, native_items=positions[r["pmid"]])
            for r in report[key]
            if r["pmid"] != CONTROL_ID
        ]
    return dict(
        inputs=PINS,
        control=control_result,
        comparison=report,
        pmids=len(positions),
        item_positions=sum(map(len, positions.values())),
        distinct_pmid_field_titles=len(names),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "taxdump", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    saved = None if args.pilot else checked(args.verified_pilot.read_bytes(), PILOT_SHA)
    result = measure(args.root, args.taxdump, args.pilot)
    if saved is not None and saved != encoded(result["control"]):
        raise ValueError("Persisted control differs from full")
    data = encoded(result)
    save_once(args.out, data)
    checked(args.out.read_bytes(), digest(data))


if __name__ == "__main__":
    main()
