"""Compare the 77 historical BacDive originals with the released DOI roster and field maps.

For EdgeMech #321, 2026-12-12. Run pilot then full with the same --root evidence
directory and --out private directory. Reports retain only occurrence and citation metadata.
"""

import argparse
import csv
import gzip
import io
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import lines
from compare_release_doi_field_candidates_20261211 import (
    CONTROL,
    GROUP_SUMMARY,
    PILOT,
    RESIDUAL,
    classify,
    physical_roster,
    sources,
)
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CENSUS = ("task166-census-281-20261212/handoff/exact-772.tsv",
          "f6eda4476a7e407d1b7f99b5c8eaa8a7c7f45902d8c2781ffadabb6e317fb157")
INDEX = ("task166-citation-attachment-281-20261212/index-772.tsv",
         "5138e01a849deea4918ca6cb1b14e6924e78ca89f224769e71cd467b9941a56b")
FULL = "f1fa32fdb1ad6c177956ecf6111eab89c03ed9b7d8e5b9ff2afad35b1374c7b3"


def historical(root):
    physical = list(csv.reader(io.StringIO(checked_file(root / CENSUS[0], CENSUS[1]).decode()), delimiter="\t"))
    index = list(csv.DictReader(io.StringIO(checked_file(root / INDEX[0], INDEX[1]).decode()), delimiter="\t"))
    projected = [(r["ordinal"], r["occurrence_id"], r["row_sha256"], r["census_role"]) for r in index]
    require(sorted(projected) == sorted(map(tuple, physical)) and len(index) == 772
            and len({r["ordinal"] for r in index}) == 772, "Exact physical/citation census mismatch")
    result = {int(r["ordinal"]): {"ordinal": int(r["ordinal"]), "occurrence_id": r["occurrence_id"],
                                  "row_sha256": r["row_sha256"]}
              for r in index if r["primary_knowledge_source"] == "infores:bacdive"
              and r["census_role"] == "historical_only"}
    require(len(result) == 77 and CONTROL in result, "Historical primary census differs")
    return result


def positions(record, row, doi):
    """Retain typed identifiers only on uniquely resolved numbered items of each position."""
    witnesses = []
    for candidate in row["candidates"]:
        bindings = []
        local_dois, local_pmids, same_item_pmids = set(), set(), set()
        for binding in candidate["reference_bindings"]:
            pointers = binding["candidate_items"]
            data = {"reference_id": binding["reference_id"], "candidate_items": pointers}
            if len(pointers) == 1:
                ptr = pointers[0]
                require(re.fullmatch(rf"/{record['record_index']}/Reference(?:/[0-9]+)?", ptr),
                        "Bound pointer is outside the record's numbered references")
                item = record["citation_items"].get(ptr, {})
                require(not item or item["role"] == "reference_doi", "Non-reference citation owner")
                dois = {d[2] for d in item.get("dois", [])}
                pmids = {p[1] for p in item.get("pmids", {}).values()}
                require(all(p.rsplit("/", 1)[0] == ptr for p in item.get("pmids", {}))
                        and all(d[0].rsplit("/", 1)[0] == ptr for d in item.get("dois", [])),
                        "Identifier field belongs to a different item")
                data.update(resolution="unique_item", item_dois=sorted(dois), item_pmids=sorted(pmids))
                local_dois.update(dois)
                local_pmids.update(pmids)
                if doi in dois:
                    same_item_pmids.update(pmids)
            else:
                data["resolution"] = "ambiguous_item" if pointers else "missing_item"
            bindings.append(data)
        require(local_dois == set(candidate["doi"]) and local_pmids == set(candidate["pmid"]),
                "Numbered-item identifiers disagree with position summary")
        witnesses.append({"position": candidate["position"], "reference_bindings": bindings,
                          "has_release_doi": doi in local_dois,
                          "same_item_pmids_with_release_doi": sorted(same_item_pmids)})
    return witnesses


def measure(root, cohort, pilot):
    pin = PILOT if pilot else FULL
    roster, _, _ = physical_roster(root, pin, pilot)
    results = {}
    by_predicate = defaultdict(set)
    for n, identity in cohort.items():
        original = dict(identity)
        if n in roster:
            physical = roster[n]
            require(physical["row_sha256"] == identity["row_sha256"], "Released DOI belongs to different row")
            original.update(released_doi=physical["doi"], predicate=physical["predicate"])
            by_predicate[physical["predicate"]].add(n)
        else:
            original.update(released_doi=None, status="absent_from_literal_release_doi_roster")
        results[n] = original

    pins = {}
    maps = sources(root)
    outstanding = {n for group in by_predicate.values() for n in group}
    for pred, ordinals in by_predicate.items():
        if pred not in maps:
            continue
        source = maps[pred]
        pins[source[0]] = source[1]
        for record in lines(root, source):
            for row in record["originals"]:
                n = row["ordinal"]
                if n not in ordinals:
                    continue
                orig = results[n]
                require(n in outstanding and all(row[k] == orig[k] for k in ("occurrence_id", "row_sha256")),
                        "Repeated or mismatched candidate-map identity")
                outstanding.remove(n)
                doi = orig["released_doi"]
                witnesses = positions(record, row, doi)
                orig.update(status=classify(record, row, doi), source_map=source[0],
                            record_index=record["record_index"], source_class=row["source_class"],
                            positions=witnesses, matching_positions=sum(p["has_release_doi"] for p in witnesses))
    if outstanding:
        raw = gzip.decompress(checked_file(root / RESIDUAL[0], RESIDUAL[1])).decode()
        pins[RESIDUAL[0]] = RESIDUAL[1]
        for r in csv.DictReader(io.StringIO(raw), delimiter="\t"):
            n = int(r["row_number"])
            if n in outstanding:
                orig = results[n]
                require(all(orig[k] == r[k] for k in ("occurrence_id", "row_sha256")), "Residual identity differs")
                orig["status"] = "outside_physically_mapped_population"
                outstanding.remove(n)
        for n in outstanding:
            results[n]["status"] = "no_verified_field_map_match"
    return {"source_pins": dict([CENSUS, INDEX]), "release_roster_manifest_sha256": pin,
            "field_map_index_sha256": GROUP_SUMMARY, "compared_maps": pins, "originals": results,
            "dispositions": dict(Counter(r["status"] for r in results.values())),
            "distinct_literal_release_dois": len({r["released_doi"] for r in results.values() if r["released_doi"]})}


def run(root, out, phase):
    cohort = historical(root)
    pilot = measure(root, {CONTROL: cohort[CONTROL]}, True)
    witness = pilot["originals"][CONTROL]
    require(witness["status"] == "matched_unique_position" and len(witness["positions"]) == 1
            and witness["positions"][0]["reference_bindings"] == [
                {"reference_id": "32480", "candidate_items": ["/10001/Reference/3"], "resolution": "unique_item",
                 "item_dois": ["10.1128/msphere.00237-17"], "item_pmids": ["28776041"]}],
            "Pilot failed to recover its released DOI and numbered reference")
    result = pilot
    if phase == "full":
        raw = encode(pilot)
        require(protected(out / "pilot.json") == raw, "Persisted pilot differs")
        result = measure(root, cohort, False)
        require(result["originals"][CONTROL] == witness, "Full pilot differs")
        result["pilot_sha256"] = digest(raw)
    publish(out / (phase + ".json"), encode(result), allow_identical=True)
    print(digest(encode(result)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["pilot", "full"])
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    run(args.root, args.out, args.phase)
