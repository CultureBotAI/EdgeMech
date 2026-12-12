"""Compare retained recurrent Crossref work registrations with the unresolved v9 bibliography.

Run the two offline controls, reopen their saved result, then compare every distinct
work pair. Search positions and native citation positions retain separate owners.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from compare_crossref_bibliographic_search_20261212 import page_range
from match_retained_crossref_to_unresolved_20261212 import compare_one
from unresolved_crossref_comparison_sources_20261212 import (
    INPUTS,
    bibliography,
    loaded,
    native_works,
    registry,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PACKAGE = "recurrent-pmid-work-identification-20261211/short-page-recovery/verified-package/"
SOURCES = {
    "v9": ("portable-annales-v9-20261212/item-attributions-v9.tsv.gz",
           "3a52a81ccb475837e9547a5d2372269f836482669eee8b04b07975a779a05430"),
    "recurrent_zip": (PACKAGE + "crossref-bibliographic-responses.zip",
                      "42e8d08f537fc94c29d6c930f7fd5d2a5eb9853b8cb7ba856550b51c38d8f248"),
    "recurrent_results": (PACKAGE + "full.json",
                          "3efc77f9162820c8e348045a6bb4cb9664a4ac219386effc913ebb0ac54ad9f7"),
    "positive": ("crossref-pii-work-comparison-20261211/crossref-results/verified/outside-positive.json",
                 "0d898853072cd8413b212b584ce478979650bd69d92fdd31f4fdf31d1f51c37b"),
}
ASSIGNED = {"6508070", "6508078", "6651128"}
NEGATIVE = "2463459"
NEGATIVE_DOI = "10.1134/s0026261725604828"


def source(root, key):
    path, sha = SOURCES[key]
    return checked_file(root / path, sha)


def current_slots(previous, rows):
    """Recover every native predecessor position and remove only its verified v9 assignments."""
    remaining = {u: positions for u, positions in previous.items() if u not in ASSIGNED}
    prior = {p["item_pointer"]: (u, p) for u, pp in previous.items() for p in pp}
    seen = set()
    for r in rows:
        if r["v8_confirmed_doi"]:
            continue
        ptr = r["item_pointer"]
        require(ptr in prior and ptr not in seen, "Unexpected predecessor pointer")
        uid, original = prior[ptr]
        require(r["pmid"] == uid and all(r[k] == v for k, v in original.items()),
                "Native item owner differs")
        if uid in ASSIGNED:
            require(r["v9_confirmed_doi"] and r["v9_confirmed_doi"] == r["annales_registered_doi"].lower(),
                    "Expected a verified v9 article assignment")
        else:
            require(not r["v9_confirmed_doi"], "Unexpected new assignment")
        seen.add(ptr)
    require(seen == set(prior), "Missing predecessor position")
    return remaining


def positive(root):
    control = json.loads(source(root, "positive"))
    registered = json.loads(checked_file(root / control["crossref"], control["crossref_sha256"]))
    work = registered.get("message", registered)
    with ZipFile(io.BytesIO(checked_file(root / control["archive"], control["archive_sha256"]))) as z:
        raw = z.read(control["member"])
    require(digest(raw) == control["member_sha256"], "Different MED response")
    i = int(control["pointer"].removeprefix("/resultList/result/"))
    r = json.loads(raw)["resultList"]["result"][i]
    require(r["source"] == "MED" and r["pmid"] == r["id"] == control["pmid"]
            and work["DOI"].lower() == r["doi"].lower() == control["doi"].lower(),
            "Different positive publication")
    j = r["journalInfo"]
    a, b = page_range(r["pageInfo"])
    native = {
        "title": r["title"], "vernacular_title": "", "journal": j["journal"]["title"],
        "issn": j["journal"]["issn"], "volume": j["volume"], "issue": j["issue"],
        "date": {"Year": j["yearOfPublication"]}, "pagination": {"StartPage": a, "EndPage": b},
        "authors": [{"LastName": x["lastName"], "Initials": x.get("initials", "")}
                    for x in r["authorList"]["author"]],
    }
    # The common evaluator names its native/serial slots for the production PubMed inputs.
    # For this outside control both serial values and the article fields come from the same MED record.
    record = {"efetch": native, "esummary": {"issn": j["journal"]["issn"], "essn": j["journal"]["essn"]},
              "pii": {"article_ids": []}, "summary_pii": [],
              "evidence": {k: control[k] for k in ("archive", "member", "member_sha256", "pointer")},
              "scope": "Outside positive, retained Europe PMC MED record"}
    position = {"member": control["crossref"], "sha256": control["crossref_sha256"],
                "json_pointer": control["crossref_pointer"]}
    uid = control["pmid"]
    row = compare_one(uid, record, [], {control["doi"].lower(): {"item": work, "positions": [position]}},
                      set(), {uid: {"registry_leads": []}})
    check_positive_row(row, control, position)
    return dict(control, comparison_row=row)


def check_positive_row(row, control, position):
    expected = {"doi": control["doi"].lower(), "basis": "strong_bibliographic_corroboration",
                "fields": control["fields"], "positions": [position]}
    require(row["pmid"] == control["pmid"] and not row["prior_query_target"]
            and row["native_items"] == [] and row["candidates"] == [expected],
            "Known outside positive did not emit its original registered DOI and position")


def checked_pilot(saved, current):
    require(saved == current, "Previously saved controls differ")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--pilot-sha256")
    args = p.parse_args()
    root = args.root
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    known = positive(root)
    prior, history = bibliography(root)
    with gzip.open(io.BytesIO(source(root, "v9")), "rt", encoding="utf-8") as f:
        slots = current_slots(prior, csv.DictReader(f, delimiter="\t"))
    require(len(slots) == 1013 and sum(map(len, slots.values())) == 1227, "Different v9 set")
    report = json.loads(source(root, "recurrent_results"))
    arc = source(root, "recurrent_zip")
    require(report["archive_sha256"] == digest(arc), "Source results belong to a different ZIP")
    lengths = {r["pmid"]: len(r["candidates"]) for r in report["rows"]}
    require(len(lengths) == len(report["rows"]) == 127 and
            Counter(lengths.values()) == {4: 1, 5: 126} and lengths["2232143"] == 4,
            "Different retained first pages")
    works, targets = registry(arc, expected_dois=592, expected_targets=127, page_lengths=lengths)
    earlier, _ = registry(loaded(root, "crossref"))
    require(not (earlier.keys() & works.keys()) and known["pmid"] not in slots
            and known["doi"].lower() not in works, "Duplicate earlier coverage or outside control")
    negative = works[NEGATIVE_DOI]
    require(any(p["query_pmid"] == NEGATIVE and p["json_pointer"] == "/message/items/0"
                for p in negative["positions"]), "Different negative source record")
    native = native_works(root, slots, {NEGATIVE})[NEGATIVE]
    rejected = compare_one(NEGATIVE, native, slots[NEGATIVE], {NEGATIVE_DOI: negative}, targets, history)
    require(not rejected["candidates"], "Negative control generated a candidate")
    pilot = encoded({"inputs": INPUTS | SOURCES, "positive": known, "negative": rejected,
                     "negative_doi": NEGATIVE_DOI, "negative_positions": negative["positions"]})
    pilot_path = args.out / "controls.json"
    if args.phase == "pilot":
        publish(pilot_path, pilot, allow_identical=True)
        return
    require(args.pilot_sha256, "Expected the saved control digest")
    checked_pilot(checked_file(pilot_path, args.pilot_sha256), pilot)
    all_native = native_works(root, slots, set(slots))
    counts, flags, source_extents = {}, [], Counter()
    for uid, record in all_native.items():
        row = compare_one(uid, record, slots[uid], works, targets, history)
        group = "previously_queried" if uid in targets else "outside_queried"
        count = counts.setdefault(group, Counter())
        count["pmids"] += 1
        count["native_positions"] += len(slots[uid])
        count["pairs"] += len(works)
        source_extents[record["scope"]] += 1
        if row["candidates"]:
            count["pmids_with_candidates"] += 1
            count["native_positions_with_candidates"] += len(slots[uid])
            count["candidate_pairs"] += len(row["candidates"])
            flags.append(row)
    out = {"inputs": INPUTS | SOURCES, "controls_sha256": digest(pilot), "counts": counts,
           "distinct_dois": len(works), "returned_positions": sum(lengths.values()),
           "earlier_349_doi_overlap": 0, "source_extents": source_extents, "candidate_rows": flags,
           "scope": "Retained work-owned fields. Candidate flags require individual interpretation."}
    publish(args.out / "comparison.json", encoded(out), allow_identical=True)


if __name__ == "__main__":
    main()

