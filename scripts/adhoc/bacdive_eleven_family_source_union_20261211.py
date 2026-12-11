"""Join the #878 citation lookup to #875 and the same 712-original census, 2026-12-11.

Private outputs contain identifier/source statistics and the dated physical census matches.
The one-original control checks both alternative reference owners in the original raw array.
"""
import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path

import bacdive_ten_family_source_union_20261211 as ten
import ijson
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

nine, seven = ten.nine, ten.seven
TEN = ("bacdive-ten-family-source-union-20261211/full.json",
       "83d8e09bc5bf3fd38a3a760debda1d2345ad7aba8406c47557092d5c43cbf2c5")
SOURCE = "bacdive-positive-activity-citations-20261211/final/"
POSITIVE = (SOURCE + "originals.jsonl.gz", "c32bc4c5bb0f407da524c77258f7e4acd94d14a3985e24767e7732dac2569d96")
PILOT = (SOURCE + "pilot.json.gz", "0627ec08b51164233c6dfa3935817acde6111fdaa8d414c73b791c9fda0e1710")
SUMMARY = (SOURCE + "summary.json", "1c3b1e7d0843b24d815c91cc497df4ad5cff9208b859e2106447223ed3de3b74")
EARLIER = ("opposing-well-source-queue-20261210/full-574.json.gz",
           "bee110a5cddcb403d0d5e32d00978807093c4fcaed04a604eb929b9e0b171411")
FAMILY = "positive_activity"


def check_raw_owner(raw, record_index, candidate):
    section, entry, field = candidate["position"]
    section_data = list(raw["Physiology and metabolism"].values())[section]
    owner = section_data if entry is None else section_data[entry]
    require(list(owner.values())[field] == "+", "Pilot raw field differs")
    binding, = candidate["reference_bindings"]
    pointer, = binding["candidate_items"]
    item = int(pointer.rsplit("/", 1)[1])
    require(item >= 0 and pointer == f"/{record_index}/Reference/{item}", "Invalid raw reference pointer")
    reference = raw["Reference"][item]
    raw_id = str(owner["@ref"])
    require(raw_id == str(reference["@id"]) == binding["reference_id"], "Wrong pilot reference owner")
    dois = sorted({m[3] for m in doi_literals(reference.get("doi/url", ""))})
    pmids = [str(reference["pubmed"])] if reference.get("pubmed") else []
    require(dois == candidate["doi"] and pmids == candidate["pmid"], "Pilot field identifiers differ")
    return dict(source=candidate["source"], position=candidate["position"], reference_item=pointer,
                reference_id=raw_id, doi=dois, pmid=pmids)


def control(record, raw_path):
    row, = record["originals"]
    index = record["record_index"]
    with io.BytesIO(checked_file(raw_path, RAW_SHA)) as stream:
        raw = next(islice(ijson.items(stream, "item"), index, index + 1))
    owners = [check_raw_owner(raw, index, c) for c in row["candidates"]]
    direct, common, possible = seven.candidates(row)
    require(row["source_class"] == "convergent_entry_and_panel" and not direct and not common
            and len(possible) == 1 and {o["source"] for o in owners} == {"entry", "panel"},
            "Pilot DOI must be specific to one alternative")
    return dict(**{k: row[k] for k in ten.ID}, producer=row["producer"], record_index=index, owners=owners,
                source_class=row["source_class"], possible_only_doi=sorted(possible),
                lookup_pilot_sha256=PILOT[1], raw_sha256=RAW_SHA)


def replay_ten(root, joined, prior):
    nine_report = json.loads(seven.read(root, ten.NINE))
    ten.replay_nine(root, joined, nine_report)
    collection = ten.add_collection(root, joined, prior["pilot"])
    require(collection == prior["collection_sources"] and joined.coverage == prior["per_family_originals"]
            and joined.keys == prior["keys"] and joined.totals() == prior["field_key_totals"]["ten"]
            and joined.census_report() == prior["physical_review_overlap"]
            and len(joined.ordinals) == prior["distinct_ordinals"]
            and len(joined.occurrences) == prior["distinct_occurrence_ids"], "Ten-family replay differs")


def role_sets(keys):
    return {role: {k for k, families in keys.items() if any(group.get(role) for group in families.values())}
            for role in (nine.DIRECT, nine.COMMON, nine.ANY)}


def previous_panels(root):
    controls = {}
    for record in nine.compressed(root, EARLIER)["records"]:
        parent, = record["panel_references"]
        item, = parent["candidates"]
        keys = {record["record_doi_mentions"][i]["normalized_doi"] for i in item["doi_mentions"]}
        for original in record["occurrences"]:
            if original["sign"] == "+":
                ordinal = original["ordinal"]
                require(ordinal not in controls, "Duplicate earlier panel original")
                controls[ordinal] = original["row_sha256"], item["pointer"], keys
    require(len(controls) == 9618, "Earlier panel cohort differs")
    return controls


def match_panel(row, expected):
    sha, pointer, keys = expected
    require(row["row_sha256"] == sha and any(
        c["source"] == "panel" and set(c["doi"]) == keys
        and any(b["candidate_items"] == [pointer] for b in c["reference_bindings"])
        for c in row["candidates"]), "Earlier panel citation or physical original differs")


def add_positive(root, joined, pilot_record, summary):
    classes = defaultdict(Counter)
    earlier = previous_panels(root)
    pilot_row, = pilot_record["originals"]
    pilot_count = records = 0
    for record in seven.lines(root, POSITIVE):
        records += 1
        for row in record["originals"]:
            if row["ordinal"] in earlier:
                match_panel(row, earlier.pop(row["ordinal"]))
            if row["ordinal"] == pilot_row["ordinal"]:
                require(dict(record, originals=[row]) == pilot_record, "Expanded control differs")
                pilot_count += 1
            direct, common, possible = seven.candidates(row)
            joined.add(FAMILY, row, direct, common, possible)
            counts = classes[row["source_class"]]
            counts["originals"] += 1
            counts["with_typed_doi"] += bool(possible)
            counts["with_doi_common_to_all_candidates"] += bool(common)
            counts["with_candidate_doi_but_no_common_doi"] += bool(possible and not (direct or common))
    source = summary["verification"]
    require(not earlier and positive_counts_match(classes, source["by_class"]) and records == source["counts"]["records"]
            and pilot_count == 1 and summary["lookup_sha256"] == POSITIVE[1] and summary["pilot_sha256"] == PILOT[1],
            "Positive family differs from its source or saved control")
    own = {k: {FAMILY: fs[FAMILY]} for k, fs in joined.keys.items() if FAMILY in fs}
    sets = role_sets(own)
    require(len(sets[nine.DIRECT]) == source["counts"]["distinct_single_candidate_doi_keys"]
            and len(sets[nine.ANY]) == source["counts"]["distinct_candidate_doi_keys"], "Positive family keys differ")
    return classes, sets


def positive_counts_match(classes, expected):
    return classes.keys() == expected.keys() and all(
        all(value == expected[cls].get(key, 0) for key, value in counts.items())
        for cls, counts in classes.items())


def compare(root, prior, pilot_record, pilot):
    raw_keys = gzip.decompress(seven.read(root, seven.ROSTER)).decode().splitlines()
    roster = set(raw_keys)
    require(len(raw_keys) == len(roster) == 84671, "Different typed roster")
    joined = ten.CensusJoin(roster, seven.read(root, ten.LEDGER))
    replay_ten(root, joined, prior)
    before = role_sets(joined.keys)
    summary = json.loads(seven.read(root, SUMMARY))
    classes, added = add_positive(root, joined, pilot_record, summary)
    total = len(joined.ordinals)
    sizes = {**nine.SIZES, ten.FAMILY: 151558, FAMILY: 438289}
    require({f: c["originals"] for f, c in joined.coverage.items()} == sizes
            and total == len(joined.occurrences) == sum(sizes.values()), "Eleven-family enrollment differs")
    census = joined.census_report()
    census["outside_eleven"] = census.pop("outside_ten")
    keys = {r: dict(positive=len(added[r]), prior=len(before[r]), shared=len(added[r] & before[r]),
                    additional=sorted(added[r] - before[r]), combined=len(added[r] | before[r])) for r in before}
    positives = summary["counts"]
    return dict(pilot=pilot, distinct_ordinals=total, distinct_occurrence_ids=total,
                eligible_primary_bacdive=prior["eligible_primary_bacdive"],
                outside_eleven=prior["eligible_primary_bacdive"] - total,
                per_family_originals=joined.coverage, keys=joined.keys, positive_key_comparison=keys,
                promoted_previous_possible_to_direct=sorted((added[nine.DIRECT] & before[nine.ANY]) - before[nine.DIRECT]),
                positive_source_classes=classes,
                positive_record_context={k: v for k, v in positives.items() if k.startswith("originals_with_record_")},
                field_key_totals={"ten": prior["field_key_totals"]["ten"], "eleven": joined.totals()},
                roster_without_any_field_key=len(roster - joined.keys.keys()),
                physical_review_overlap=census, scientific_assessments_added=0,
                inputs={**prior["inputs"], **dict([TEN, PILOT, POSITIVE, SUMMARY, EARLIER])})


def run(root, raw, out, verified):
    record = nine.compressed(root, PILOT)
    pilot = control(record, raw)
    if verified is None:
        result = pilot
    else:
        require(protected(verified) == encode(pilot), "Persisted original control differs")
        result = compare(root, json.loads(seven.read(root, TEN)), record, pilot)
    body = encode(result)
    publish(out, body)
    require(protected(out) == body, "Persisted output differs")
    print(digest(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "raw", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.raw, args.out, args.verified_pilot)


if __name__ == "__main__":
    main()
