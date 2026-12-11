"""Locate 15 non-mEDRA candidate works in retained native and census citation metadata.

EdgeMech #321, 2026-12-11. Read six pinned administrative sources. Emit work
identifiers, citation positions and bounded release/census links. No source acquisition.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PINS = {
    "doi-42-ra-source-20261211/full.json": "1f93faf0850413dff5f5a0d008c9daaa9b66dd902bfc7baa34222325f4a61738",
    "portable-bacdive-openalex-doi-20261211/item-attributions-v4.tsv.gz":
        "b28f40a18223e0cbe8b6c345bdc3dbfbbc470a78df3d4c589959db9a9b90474b",
    "pmid-only-item-source-crosswalk-20261211/full.json.gz":
        "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
    "task126-eight-retrospective-citations-261-20261211/index-752.json":
        "51c1378d97e4c0221646bde28b447b716bee1950bd40d6c2cbd0268d3a28fcc7",
    "task126-historical-census-261-20261211/handoff/exact-752.tsv":
        "72608d2b7ceaea8bb1c41ab490105cb06ee31bfe2baaf727bd8853d21275aa0e",
    "bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz":
        "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e",
}
PILOT = "89996c529a5d15e8c33c3dd2f9e9a8ce11b0e91a8d4ebda3a2a7a901f918f505"


def works(agency, candidates, native, dois):
    answers = {}
    for doi in dois:
        rows = [r for r in candidates if r["openalex_candidate_doi"] == doi]
        require(rows and len({r["pmid"] for r in rows}) == 1, "Expected exactly one candidate PMID")
        found = []
        for r in rows:
            n = native[r["item_pointer"]]
            require(r["disposition"] == "outside_checked_registry" and not r["v4_confirmed_doi"]
                    and (r["pmid"], r["native_role"], r["record_pointer"]) ==
                    (n["pmid"], n["source_role"], n["raw_record_pointer"]), "Candidate item mismatch")
            found.append({"item_pointer": r["item_pointer"], "record_pointer": r["record_pointer"],
                          "bacdive_id": n["bacdive_id"], "role": r["native_role"]})
        answers[doi] = {"pmid": rows[0]["pmid"], "agency": agency[doi]["agency"], "native_items": found,
                        "census_same_raw_records": [], "census_literal_identifiers": [],
                        "census_record_doi_occurrences": [], "mapped_field_hits": []}
    return answers


def compare(root, answers, census, exact, field_data):
    items = {item["item_pointer"]: doi for doi, row in answers.items() for item in row["native_items"]}
    by_record = defaultdict(set)
    by_key = {}
    for doi, row in answers.items():
        by_key["doi", doi] = by_key["pmid", row["pmid"]] = doi
        for item in row["native_items"]:
            by_record[item["bacdive_id"], item["record_pointer"]].add(doi)
    for case in census:
        ordinal = case["ordinal"]
        identity = (case["occurrence_id"], case["row_sha256"], case["census_role"])
        require(exact[ordinal] == identity, "Different physical census row")
        lookup = json.loads(checked_file(root / case["report_path"], case["report_sha256"]))
        require((lookup["ordinal"], lookup["occurrence_id"], lookup["row_sha256"]) ==
                (ordinal, *identity[:2]), "Case report identity differs")
        for token in case["release_literal_identifiers"]:
            match = by_key.get((token["kind"], token["key"]))
            if match:
                answers[match]["census_literal_identifiers"].append({"ordinal": ordinal, **token})
        if "strains" not in lookup:
            require("raw_mentions" in lookup and "field_bindings" in lookup, "Unrecognized compact report")
            compact_indices = set()
            for mention in lookup["raw_mentions"]:
                ptr = mention["pointer"]
                m = re.match(r"^/([0-9]+)(?:/|$)", ptr)
                if m:
                    compact_indices.add("/" + m[1])
                if mention["normalized_doi"] in answers:
                    answers[mention["normalized_doi"]]["census_record_doi_occurrences"].append(
                        {"ordinal": ordinal, "pointer": ptr, "role": mention["role"]})
            for (bid, ptr), matches in by_record.items():
                if ptr in compact_indices:
                    for match in sorted(matches):
                        answers[match]["census_same_raw_records"].append(
                            {"ordinal": ordinal, "row_sha256": identity[1], "record_pointer": ptr,
                             "native_item_bacdive_id": bid, "census_role": identity[2],
                             "basis": "compact report raw citation pointer"})
            continue
        for strain in lookup["strains"]:
            for rec in strain["records"]:
                for match in sorted(by_record.get((strain["bacdive_id"], rec["record_pointer"]), ())):
                    answers[match]["census_same_raw_records"].append(
                        {"ordinal": ordinal, "row_sha256": identity[1], "bacdive_id": strain["bacdive_id"],
                         "record_pointer": rec["record_pointer"], "census_role": identity[2]})
                for occurrence in rec["doi_occurrences"]:
                    match = occurrence["normalized_doi"]
                    if match in answers:
                        answers[match]["census_record_doi_occurrences"].append(
                            {"ordinal": ordinal, "pointer": occurrence["pointer"], "role": occurrence["role"]})
    pattern = re.compile(b"|".join(re.escape(json.dumps(ptr).encode()) for ptr in items))
    with gzip.GzipFile(fileobj=io.BytesIO(field_data)) as stream:
        for line in stream:
            if not pattern.search(line):
                continue
            row = json.loads(line)
            for _, pointer, _ in row["field_to_reference_item_and_doi"]:
                if pointer in items:
                    ordinal = row["ordinal"]
                    if ordinal in exact:
                        require(exact[ordinal][:2] == (row["occurrence_id"], row["row_sha256"]), "Field census drift")
                    answers[items[pointer]]["mapped_field_hits"].append(
                        {"item_pointer": pointer, "ordinal": ordinal, "in_census": ordinal in exact})
    return answers


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("pilot", "full"))
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    ra, item_raw, native_raw, census_raw, exact_raw, fields = [
        checked_file(args.root / path, pin) for path, pin in PINS.items()]
    agency = {doi: r for doi, r in json.loads(ra)["by_doi"].items()
              if r["agency"] in {"DataCite", "JaLC", "CNKI"} and r["state"] == "agency_returned"}
    require(Counter(r["agency"] for r in agency.values()) == {"DataCite": 7, "JaLC": 5, "CNKI": 3}, "Agency set differs")
    candidates = list(csv.DictReader(io.StringIO(gzip.decompress(item_raw).decode()), delimiter="\t"))
    native = {n["item_pointer"]: n for n in json.loads(gzip.decompress(native_raw))["rows"]}
    census = json.loads(census_raw)["originals"]
    exact = {int(n): (identifier, sha, role) for n, identifier, sha, role in
             csv.reader(io.StringIO(exact_raw.decode()), delimiter="\t")}
    require(len(census) == len(exact) == len({r["ordinal"] for r in census}) == 752, "Different census membership")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    first = "10.11501/3055203"
    pilot_path = args.out / "pilot.json"
    if args.phase == "full":
        saved = checked_file(pilot_path, PILOT)
        pilot = json.loads(saved)
        require(pilot["inputs"] == PINS and set(pilot["works"]) == {first}, "Different source control")
    selected = [first] if args.phase == "pilot" else sorted(agency)
    results = works(agency, candidates, native, selected)
    compare(args.root, results, census, exact, fields)
    data = {"inputs": PINS, "works": results, "scope": "OpenAlex candidate associations. Record membership, "
            "release identifiers and established unique field-item links have separate meanings."}
    if args.phase == "full":
        require(encoded(results[first]) == encoded(pilot["works"][first]), "Pilot differs")
        data["pilot_sha256"] = digest(saved)
    publish(args.out / (args.phase + ".json"), encoded(data), allow_identical=True)


if __name__ == "__main__":
    main()
