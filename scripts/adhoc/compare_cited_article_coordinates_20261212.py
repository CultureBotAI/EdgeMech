"""Compare Crossref cited-work DOIs and coordinates against native PMID-only bibliography records.

2026-12-12, #321. Accept private, pinned inputs. Produce one source control or a finite
offline list of same-title or same-year/volume/first-page leads. No DOI is assigned.
"""

import argparse
import csv
import gzip
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_retained_publisher_item_identifiers_20261211 import crossref_works, unresolved_items
from find_retained_registry_openalex87_20261211 import responses
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require


def norm(value):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value or "").casefold()))


def pair(ref, parent):
    doi = ref.get("DOI")
    if not isinstance(doi, str) or not re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi, re.I):
        return None
    return {
        "cited_doi": doi,
        "citing_doi": parent,
        "title": ref.get("article-title"),
        "author": ref.get("author"),
        "journal": ref.get("journal-title"),
        "year": ref.get("year"),
        "volume": ref.get("volume"),
        "first_page": ref.get("first-page"),
        "doi_asserted_by": ref.get("doi-asserted-by"),
    }


def cited_records(raw):
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return
    for ptr, work in crossref_works(obj):
        parent = work.get("DOI")
        if not parent:
            continue
        for i, ref in enumerate(work.get("reference", [])):
            row = pair(ref, parent)
            if row:
                yield f"{ptr}/reference/{i}", row, norm(ref.get("unstructured"))


def pilot(root, cfg):
    ctl = cfg["control"]
    name, pin = ctl["source"]
    got = [
        row
        for ptr, row, _ in cited_records(checked_file(root / name, pin))
        if ptr == ctl["pointer"]
    ]
    require(
        len(got) == 1 and got[0] == ctl["fields"] and got[0]["cited_doi"] != got[0]["citing_doi"],
        "Cited-work control differs",
    )
    return {"path": name, "sha256": pin, "pointer": ctl["pointer"], "cited": got[0]}


def coordinates(year, volume, page):
    volume_key = (volume or "").strip().casefold()
    first = re.match(r"^([a-z]*[0-9]+(?:\.[0-9]+)*[a-z]*)(?=$|\s*[-‐‑–—,]\s*\S)", (page or "").strip(), re.I)
    if not (re.fullmatch(r"[0-9]{4}", year or "") and volume_key and first):
        return None
    return year, volume_key, first[1].casefold()


def targets(root, cfg, only_uid=None):
    def src(key):
        name, pin = cfg["inputs"][key]
        return checked_file(root / name, pin)

    loc = json.loads(src("locators"))["by_pmid"]
    rows = csv.DictReader(io.StringIO(gzip.decompress(src("items")).decode()), delimiter="\t")
    cohort, _ = unresolved_items(rows, loc, "v10_confirmed_doi", 1223, None)
    held = {r["pmid"] for r in json.loads(src("exclusions"))["inventory"]}
    require(len(held) == 43 and held <= cohort.keys(), "Different excluded cohort")
    keep = cohort.keys() - held - set(cfg["other_excluded_pmids"])
    if only_uid is not None:
        require(only_uid in keep, "Case control outside the eligible cohort")
        keep = {only_uid}
    result = {}
    with ZipFile(io.BytesIO(src("pubmed"))) as archive:
        for page in json.loads(archive.read("manifest.json"))["pages"]:
            data = archive.read(page["member"])
            require(
                digest(data) == page["sha256"] and len(data) == page["bytes"],
                "PubMed member differs",
            )
            records = json.loads(data)["result"]
            for uid in keep.intersection(records):
                r = records[uid]
                require(
                    uid not in result
                    and records["uids"].count(uid) == 1
                    and uid == r["uid"]
                    and [i["value"] for i in r["articleids"] if i["idtype"] == "pubmed"] == [uid]
                    and not any(i["idtype"] == "doi" for i in r["articleids"])
                    and loc[uid]["source_sha256"] == page["sha256"]
                    and all(r[k] == v for k, v in loc[uid]["fields"].items()),
                    "Native PubMed identity differs",
                )
                year = re.match(r"^([0-9]{4})\b", r.get("pubdate", ""))
                coords = coordinates(year[1] if year else "", r["volume"], r["pages"])
                titles = {norm(r.get(k)) for k in ("title", "vernaculartitle")} - {""}
                result[uid] = (
                    titles,
                    coords,
                    {norm(r.get(k)) for k in ("source", "fulljournalname")} - {""},
                    {norm(x["name"]).split()[0] for x in r["authors"] if norm(x["name"])},
                    cohort[uid],
                )
    require(set(result) == keep, "Incomplete PubMed source")
    return result


def run(root, cfg, only_uid=None):
    target = targets(root, cfg, only_uid)
    by_title, by_coord = defaultdict(set), defaultdict(set)
    for uid, (titles, coords, _, _, _) in target.items():
        for title in titles:
            by_title[title].add(uid)
        if coords:
            by_coord[coords].add(uid)
    phrases = [(f" {t} ", uids) for t, uids in by_title.items() if len(t.split()) >= 6]
    name, pin = cfg["inputs"]["registry_inventory"]
    files = json.loads(checked_file(root / name, pin))
    name, pin = cfg["inputs"]["registry_extra"]
    require(name not in files, "Repeated registry source")
    files[name] = pin
    matches, stats = [], Counter()
    for name, pin in sorted(files.items()):
        for member, raw in responses(name, checked_file(root / name, pin)):
            stats["source_units"] += 1
            for ptr, row, text in cited_records(raw):
                stats["typed_reference_doi_positions"] += 1
                coords = coordinates(row["year"], row["volume"], row["first_page"])
                title_hits = by_title.get(norm(row["title"]), set())
                coordinate_hits = by_coord.get(coords, set())
                text_hits = set()
                if text:
                    phrase_text = f" {text} "
                    for phrase, uids in phrases:
                        if phrase in phrase_text:
                            text_hits.update(uids)
                for uid in sorted(title_hits | coordinate_hits | text_hits):
                    _, _, journals, authors, pointers = target[uid]
                    matches.append(
                        {
                            "pmid": uid,
                            "native_items": pointers,
                            "source": name,
                            "member": member,
                            "sha256": digest(raw),
                            "pointer": ptr,
                            **row,
                            "structured_title": uid in title_hits,
                            "unstructured_title": uid in text_hits,
                            "coordinates": uid in coordinate_hits,
                            "journal_match": norm(row["journal"]) in journals,
                            "surname_token_overlap": bool(
                                authors.intersection(norm(row["author"]).split())
                            ),
                        }
                    )
    return {
        "eligible_pmids": len(target),
        "native_items": sum(len(x[4]) for x in target.values()),
        "evidence": matches,
        "counts": dict(stats),
        "assignments": 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "case", "full"))
    for name in ("root", "config", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--config-sha", required=True)
    args = p.parse_args()
    cfg = json.loads(checked_file(args.config, args.config_sha))
    ctl = {"config_sha256": args.config_sha, **pilot(args.root, cfg)}
    path = args.out / "pilot.json"
    if args.phase == "pilot":
        publish(path, encoded(ctl), allow_identical=True)
        return
    require(path.read_bytes() == encoded(ctl), "Persisted one-reference control differs")
    uid = cfg["case_control"]["pmid"]
    case = run(args.root, cfg, uid)
    require(case["evidence"] == cfg["case_control"]["evidence"], "Case control evidence differs")
    case_data = encoded({"pilot_sha256": digest(encoded(ctl)), **case})
    case_path = args.out / "case.json"
    if args.phase == "case":
        publish(case_path, case_data, allow_identical=True)
        return
    require(case_path.read_bytes() == case_data, "Persisted single-work evidence differs")
    full = run(args.root, cfg)
    require(
        [e for e in full["evidence"] if e["pmid"] == uid] == case["evidence"], "Full case differs"
    )
    publish(
        args.out / "full.json",
        encoded({"case_sha256": digest(case_data), **full}),
        allow_identical=True,
    )


if __name__ == "__main__":
    main()
