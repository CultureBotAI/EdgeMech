#!/usr/bin/env python3
"""Build and check the 72 collection-number link decisions of 2026-12-27.

Purpose: record what to do with 72 released ``biolink:close_match`` links between
a strain or species record and a culture-collection number, and let anyone
repeat the checks behind each decision.
Inputs:  docs/reviews/collection-link-decisions-20261227.tsv. ``build`` also
         reads a local folder of earlier review notes, which is not in Git.
Outputs: ``build`` writes the table. ``rows`` and ``papers`` only print results.

  build --evidence DIR   collect the 72 rows from the earlier review notes
  rows                   rebuild every release row; compare its hash and ID
  papers [--cache DIR]   check strains and numbers in the papers and in BacDive

``papers`` sends only DOIs, PMC identifiers and BacDive record numbers, without
an account or contact address. It prints no article text.
"""

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "docs/reviews/collection-link-decisions-20261227.tsv"
MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "merged-kg_edges.tsv"
MEMBER_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
COLUMNS = (
    "decision", "ordinal", "subject", "name", "strain", "object", "printed_label",
    "supported_object", "supported_ordinal", "evidence_doi", "evidence_place",
    "occurrence_id", "row_sha256",
)
EXPECTED = {"withhold": 4, "correct": 2, "superseded": 3, "keep_on_hold": 6,
            "release_from_hold": 57}
PLACES = {"10.1007/s00284-023-03584-7": "PMC10876752",
          "10.1099/ijsem.0.006769": "PMC12210278",
          "10.1099/ijsem.0.006445": "PMC11316582",
          "10.1099/ijsem.0.007303": "PMC13819379",
          "10.3389/fmars.2022.919253": "publisher page"}
HELD_GROUPS = {
    "bacdive-ncaim-collection-5993849-20261225": 5,
    "bacdive-humaensis-collection-6042621-20261225": 8,
    "bacdive-sphingomonas-3459966-20261225": 4,
    "bacdive-paired-names-6044286-20261225": 38,
    "bacdive-kordiimonas-6044493-20261225": 2,
}
# The 2015 paper prints these three deposits; the 2016 paper only renames them.
BURKHOLDERIA = "10.1099/ijs.0.000368"
BURKHOLDERIA_STRAINS = {5993849: ("Y-47", "NCAIM B 02539"), 5996319: ("WR43", "NCAIM B 02541"),
                        6008524: ("Y-12", "NCAIM B 02543")}
POLAROMONAS, PALLEN = "10.1099/ijsem.0.007150", "10.1099/ijsem.0.006445"
LIST_232, CURTOBACTERIUM = "10.1099/ijsem.0.007303", "10.1099/ijsem.0.006152"
# ordinal: decision, subject, name, strain, object label, supported label, supported ordinal, DOI
OTHERS = {
    16869355: ("withhold", "lpsn:71892", "Polaromonas potterensis", "SM01", "ATCC 51984", "", "", POLAROMONAS),
    16869356: ("withhold", "lpsn:71892", "Polaromonas potterensis", "SM01", "CCUG 39402", "", "", POLAROMONAS),
    16869357: ("withhold", "lpsn:71892", "Polaromonas potterensis", "SM01", "JCM 31171", "", "", POLAROMONAS),
    16869358: ("withhold", "lpsn:71892", "Polaromonas potterensis", "SM01", "LMG 23393", "", "", POLAROMONAS),
    8147803: ("correct", "lpsn:50643", "Oceanitalea stevensii", "Sa1BUA1", "NCTC 14568", "NCTC 14557", "", PALLEN),
    8148194: ("correct", "lpsn:50640", "Microbacterium commune", "Re1", "NCTC 14570", "NCTC 14561", "", PALLEN),
    16859403: ("superseded", "", "Oceaniferula flava", "", "KCTC 82758", "KCTC 82748", 16859402, LIST_232),
    16906576: ("superseded", "", "Zwartia panacis", "", "KCTC 42741", "KCTC 42751", 16906577, LIST_232),
    16891062: ("superseded", "", "Streptococcus suis subsp. suis", "", "ATCC 43764", "ATCC 43765", 16891063, LIST_232),
    6513251: ("keep_on_hold", "bacdive:176236", "", "RHCJP20", "JCM 34829", "", "", CURTOBACTERIUM),
    6513254: ("keep_on_hold", "bacdive:176236", "", "RHCJP20", "GDMCC 1.2668", "", "", CURTOBACTERIUM),
    8187156: ("keep_on_hold", "lpsn:9139", "", "RHCJP20", "JCM 34829", "", "", CURTOBACTERIUM),
    6513255: ("keep_on_hold", "bacdive:176237", "", "RHCKG23", "GDMCC 1.2669", "", "", CURTOBACTERIUM),
    6513256: ("keep_on_hold", "bacdive:176237", "", "RHCKG23", "JCM 34830", "", "", CURTOBACTERIUM),
    8187165: ("keep_on_hold", "lpsn:9140", "", "RHCKG23", "JCM 34830", "", "", CURTOBACTERIUM),
}


def curie(label):
    return "kgmicrobe.strain:" + label.replace(" ", "-")


def source_row(subject, obj):
    """Return the exact release bytes of one collection link."""
    head = [subject, "biolink:close_match", obj, "skos:closeMatch"]
    if subject.startswith("kgmicrobe.strain:bacdive_"):
        page = "https://bacdive.dsmz.de/strain/" + subject.rsplit("_", 1)[1]
        cells = [*head, "infores:bacdive", "observation", "manual_agent",
                 *[""] * 14, page, *[""] * 8]
    else:
        cells = [*head, "infores:lpsn", "knowledge_assertion", "manual_agent", *[""] * 23]
    return ("\t".join(cells) + "\n").encode()


def row_problems(row):
    raw = hashlib.sha256(source_row(row["subject"], row["object"])).hexdigest()
    identity = occurrence_id(manifest_sha256=MANIFEST, member=MEMBER, member_sha256=MEMBER_SHA,
                             row_number=int(row["ordinal"]), row_sha256=raw)
    return [name for name, value in (("row_sha256", raw), ("occurrence_id", identity))
            if row[name] != value]


def read_table(path=TABLE):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def opinions(folder):
    def walk(value):
        if isinstance(value, dict):
            if "ordinal" in value and "recommendation" in value:
                yield value
            for item in value.values():
                yield from walk(item)
        elif isinstance(value, list):
            for item in value:
                yield from walk(item)
    for path in sorted(folder.rglob("OPINION-*.json")):
        yield from walk(json.loads(path.read_text(encoding="utf-8")))


def build(evidence):
    known, names, rows = {}, {}, []
    for folder in (*HELD_GROUPS, "bacdive-polaromonas-6006336-20261225",
                   "bacdive-curtobacterium-6513251-20261225"):
        held = {}
        for item in opinions(evidence / folder):
            identity = (item["occurrence_id"], item["row_sha256"])
            if known.setdefault(item["ordinal"], identity) != identity:
                raise SystemExit(f"{item['ordinal']}: the earlier notes disagree on identity")
            if item["prior"] == "hold":
                held[item["ordinal"]] = item
        if len(held) != HELD_GROUPS.get(folder, 0):
            raise SystemExit(f"{folder}: found {len(held)} held links")
        for path in sorted((evidence / folder).rglob("reviewed.tsv")):
            for line in read_table(path):
                names[int(line["ordinal"])] = (line["species"], line["object"])
        for ordinal, item in held.items():
            cited, (name, obj) = item["citation"], names[ordinal]
            doi, strain, label = (cited["naming_doi"], cited.get("published_code"),
                                  cited.get("published_label"))
            if ordinal in BURKHOLDERIA_STRAINS:
                doi, (strain, label) = BURKHOLDERIA, BURKHOLDERIA_STRAINS[ordinal]
            rows.append(("release_from_hold", ordinal, f"kgmicrobe.strain:bacdive_{item['record']}",
                         name, strain, obj, label, "", "", doi))
    register = evidence / "bacdive-kordiimonas-6044493-20261225/register-overlap/sources-232.jsonl"
    subjects = {}
    for line in register.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        known.setdefault(item["ordinal"], (item["occurrence"], item["sha256"]))
        subjects[item["ordinal"]] = item["taxon"]
    for ordinal, (decision, subject, name, strain, label, better, other, doi) in OTHERS.items():
        subject = (subject or subjects[ordinal]).replace("bacdive:", "kgmicrobe.strain:bacdive_")
        rows.append((decision, ordinal, subject, name, strain, curie(label), label,
                     curie(better) if better else "", other, doi))
    order = list(EXPECTED)
    with open(TABLE, "w", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle, delimiter="\t", lineterminator="\n")
        out.writerow(COLUMNS)
        for row in sorted(rows, key=lambda r: (order.index(r[0]), r[1])):
            out.writerow([*row, PLACES.get(row[-1], "abstract"), *known[row[1]]])


def plain(text):
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<sup>\s*T\s*</sup>|\u1d40|\(T\)", "", text)
    text = re.sub(r"</?(td|th|tr|p|title|div|li|h\d)\b[^>]*>", " ", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub("[\u2010-\u2015\u2212]", "-", text.replace("\u1d40", ""))
    return re.sub(r"\s+", " ", text)


def states_deposit(text, strain, label):
    """True if one chain of equals signs joins this strain to this number.

    A bracket, comma or semicolon ends the chain, so it cannot run on into the
    next strain's numbers. The first equals sign may be only a bracket.
    """
    number = r"[A-Za-z0-9.:/ -]{1,40}"
    chain = (rf"(?<![\w-]){re.escape(strain)}\s*(?:\(\s*=?|=)\s*(?:{number}=\s*)*?"
             rf"{re.escape(label)}(?!\w)")
    return re.search(chain, text) is not None


def fetch(url):
    for wait in (2, 6, None):
        try:
            with urllib.request.urlopen(url, timeout=40) as reply:
                return reply.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError):
            if wait is None:
                raise
            time.sleep(wait)


def paper_url(doi, place):
    service = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
    if place.startswith("PMC"):
        return f"{service}{place}/fullTextXML"
    if place == "publisher page":
        return f"https://www.frontiersin.org/journals/marine-science/articles/{doi}/full"
    query = {"query": f'DOI:"{doi}"', "resultType": "core", "format": "json"}
    return f"{service}search?{urllib.parse.urlencode(query)}"


def paper_text(body, doi, place):
    if place != "abstract":
        return plain(body)
    found = [item for item in json.loads(body)["resultList"]["result"]
             if item.get("doi", "").lower() == doi]
    return plain(found[0].get("abstractText") or "") if len(found) == 1 else ""


def paper_problems(row, text, page):
    """Compare one decision with its paper and, for BacDive records, its page."""
    decision, strain, label = row["decision"], row["strain"], row["printed_label"]
    epithet = row["name"].split()[-1] if row["name"] else ""
    problems = []
    if epithet and epithet not in text:
        problems.append("the paper does not contain the species name")
    if decision in ("release_from_hold", "keep_on_hold"):
        own = label == strain  # The strain's own designation is the released label.
        if not (own and strain in text) and not states_deposit(text, strain, label):
            problems.append("the paper does not join this strain to this number")
    elif decision == "withhold":
        if label in text or not states_deposit(text, strain, "KCTC 8096") or \
                not states_deposit(text, strain, "DSM 116566"):
            problems.append("the paper does not give the two other deposits alone")
    elif decision == "correct":
        better = row["supported_object"].split(":", 1)[1].replace("-", " ")
        entry = re.search(rf"\b{strain}\b.{{0,60}}?NCTC (\d+)", text)
        if not entry or "NCTC " + entry[1] != better:
            problems.append("the table entry gives a different number")
    elif decision == "superseded":
        better = row["supported_object"].rsplit("-", 1)[1]
        said = rf"{re.escape(row['name'])}.{{0,120}}? is {better} and not {label.split()[-1]}\b"
        if not re.search(said, text):
            problems.append("the correction is not in the list")
    if row["subject"].startswith("kgmicrobe.strain:bacdive_"):
        record = row["subject"].rsplit("_", 1)[1]
        shown = row["object"].split(":", 1)[1].replace("-", " ")
        page = plain(page)
        if f"BacDive ID {record} " not in page.replace("BacDive ID: ", "BacDive ID "):
            problems.append("the BacDive page is not this record")
        if strain not in page:
            problems.append("BacDive does not show this strain")
        if shown not in page.replace("-", " "):
            problems.append("BacDive does not show this number")
        if row["name"] and row["name"] not in page:
            problems.append("BacDive now uses another species name")
    return problems


def papers(cache):
    rows = read_table()
    wanted = {row["evidence_doi"]: paper_url(row["evidence_doi"], row["evidence_place"])
              for row in rows}
    wanted |= {row["subject"]: "https://bacdive.dsmz.de/strain/" + row["subject"].rsplit("_", 1)[1]
               for row in rows if "bacdive_" in row["subject"]}

    def load(item):
        key, url = item
        saved = cache / (re.sub(r"\W+", "_", key) + ".txt") if cache else None
        if saved and saved.exists():
            return key, saved.read_text(encoding="utf-8")
        body = fetch(url)
        if saved:
            saved.write_text(body, encoding="utf-8")
        return key, body

    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        bodies = dict(pool.map(load, wanted.items()))
    results = Counter()
    for row in rows:
        doi = row["evidence_doi"]
        text = paper_text(bodies[doi], doi, row["evidence_place"])
        found = paper_problems(row, text, bodies.get(row["subject"], ""))
        results[row["decision"], "problem" if found else "confirmed"] += 1
        if found:
            print(f"{row['ordinal']} {row['decision']}: {'; '.join(found)}")
    for (decision, outcome), count in sorted(results.items()):
        print(f"{decision}: {count} {outcome}")
    return any(outcome == "problem" for _, outcome in results)


def main():
    parser = argparse.ArgumentParser(description="Build and check the 72 link decisions.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build").add_argument("--evidence", type=Path, required=True)
    commands.add_parser("rows")
    commands.add_parser("papers").add_argument("--cache", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args.evidence)
    if args.command == "papers":
        return int(papers(args.cache))
    rows = read_table()
    bad = {row["ordinal"]: found for row in rows if (found := row_problems(row))}
    print(json.dumps({"rows": len(rows), "decisions": Counter(r["decision"] for r in rows),
                      "mismatches": bad}))
    return int(bool(bad) or Counter(r["decision"] for r in rows) != EXPECTED)


if __name__ == "__main__":
    sys.exit(main())
