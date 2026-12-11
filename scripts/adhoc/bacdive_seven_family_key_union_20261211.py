"""Join seven measured BacDive field-citation families to the frozen DOI roster, 2026-12-11.

Reads authenticated local reports from #843, #849, #850 and #856. Writes a private
one-key control or a per-DOI acquisition index. No source text or review results.
"""
import argparse
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

ROSTER = ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz",
          "82fadd10ca92289a5253388bc1f272c553f79f285f2bef344f79115d513237f0")
FOUR = ("bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz",
        "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e")
LOCATION = ("bacdive-location-field-citations-20261211/verified/summary.json",
            "319ddd1acb4cb7ab7abed5c2e19063c04715dbfbf42880e9f09cb55151007da9")
LOCATION_FULL = ("bacdive-location-field-citations-20261211/verified/full.json.gz",
                 "7f3f92f151998c794511910057494a1514c7a6980decd9d22591c1889ae4e1f6")
ACTIVITY = ("bacdive-activity-field-citations-20261211/verified/originals.jsonl.gz",
            "b585dff865c1aedda2f8e872ed2560d3391dc0a3b66fb577ad6fe9882b5f5c20")
OBSERVATION = ("bacdive-observation-field-citations-20261211/verified/originals.jsonl.gz",
               "6dce7c04660b4cc433aba55d02616fb25b3acd975951be9400256b5783a031f5")
PILOT = ("bacdive-observation-field-citations-20261211/verified/pilot.json.gz",
         "33f8f528fb761a6ce13fb3f882762692db12f4b7a525eefa713265a286801f1d")
SIZES = dict(deposit=151995, gram=15615, motility=14422, shape=15576,
             location=222880, activity=841227, observation=706765)
DIRECT, COMMON, ANY = "direct_or_single", "common_to_multiple", "any_possible"


def read(root, source):
    return checked_file(root / source[0], source[1])


def lines(root, source):
    with gzip.GzipFile(fileobj=io.BytesIO(read(root, source))) as stream:
        for line in stream:
            yield json.loads(line)


def candidates(row):
    """Separate unique-parent and common-to-every-alternative DOI support."""
    groups = [set(item["doi"]) for item in row["candidates"]]
    possible = set().union(*groups)
    if not possible or row["source_class"].startswith("unresolved"):
        return set(), set(), possible
    if len(groups) == 1:
        require(row["source_class"] in {"unique_panel", "unique_entry"}, "Wrong single-candidate class")
        return possible, set(), possible
    require(row["source_class"] in {"multiple_entry", "multiple_panel", "convergent_entry_and_panel"},
            "Unknown multi-candidate class")
    return set(), set.intersection(*groups), possible


def control(root, roster):
    envelope = json.loads(gzip.decompress(read(root, PILOT)))
    record, = envelope["records"]
    row, = record["originals"]
    candidate, = row["candidates"]
    binding, = candidate["reference_bindings"]
    pointer, = binding["candidate_items"]
    reference = record["citation_items"][pointer]
    direct, common, possible = candidates(row)
    key, = direct
    require(not common and direct == possible and key in roster and reference["role"] == "reference_doi"
            and {d[2] for d in reference["dois"]} == direct, "Unconfirmed control DOI")
    return dict(doi=key, family="observation", ordinal=row["ordinal"], occurrence_id=row["occurrence_id"],
                row_sha256=row["row_sha256"], field_position=candidate["position"], reference_item=pointer,
                source_sha256=PILOT[1], roster_sha256=ROSTER[1]), record


def summarize(keys):
    direct, common, possible = (set(k for k, counts in keys.items() if counts.get(role, 0))
                                for role in (DIRECT, COMMON, ANY))
    return {DIRECT: len(direct), COMMON: len(common), ANY: len(possible),
            "direct_or_common": len(direct | common), "possible_only": len(possible - direct - common)}


def population(root, roster, pilot, pilot_record):
    families = {name: defaultdict(Counter) for name in SIZES}
    sizes = Counter()

    def add(family, direct, common, possible):
        sizes[family] += 1
        require(possible <= roster and direct | common <= possible, "Unenrolled field DOI")
        for role, keys in ((DIRECT, direct), (COMMON, common), (ANY, possible)):
            for key in keys:
                families[family][key][role] += 1

    for row in lines(root, FOUR):
        keys = set(row["direct_dois"])
        require(keys == {k for _, _, k in row["field_to_reference_item_and_doi"] if k},
                "Qualified DOI and field items disagree")
        add(row["transform"], keys, set(), keys)

    location = json.loads(read(root, LOCATION))
    read(root, LOCATION_FULL)
    require(location["full_sha256"] == LOCATION_FULL[1] and location["with_qualified_field_doi"] == 0
            and location["with_immediate_reference"] == 0, "Location field coverage changed")
    sizes["location"] = location["eligible"]

    pilot_seen = 0
    for family, source in (("activity", ACTIVITY), ("observation", OBSERVATION)):
        for record in lines(root, source):
            for row in record["originals"]:
                add(family, *candidates(row))
                if family == "observation" and row["ordinal"] == pilot["ordinal"]:
                    require(row == pilot_record["originals"][0] and record["record_index"] == pilot_record["record_index"]
                            and record["citation_items"] == pilot_record["citation_items"], "Different population pilot")
                    pilot_seen += 1
    require(pilot_seen == 1 and sizes == SIZES, "Incomplete measured population")
    per_key = defaultdict(dict)
    all_counts = defaultdict(Counter)
    for family, keys in families.items():
        for key, counts in keys.items():
            per_key[key][family] = counts
            all_counts[key].update(counts)
    totals = summarize(all_counts)
    return dict(format="bacdive-field-key-union/v1", roster_keys=len(roster), pilot=pilot,
                eligible_by_family=sizes, total_eligible_primary_bacdive=4518786,
                keys=per_key, counts_by_family={name: summarize(keys) for name, keys in families.items()},
                counts=totals, roster_without_any_in_seven=len(roster) - totals[ANY],
                inputs=dict([ROSTER, FOUR, LOCATION, LOCATION_FULL, ACTIVITY, OBSERVATION, PILOT]),
                scientific_reviews_added=0)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    raw = gzip.decompress(read(args.root, ROSTER)).decode().splitlines()
    roster = set(raw)
    require(len(roster) == len(raw) == 84671, "Frozen key roster differs")
    pilot, record = control(args.root, roster)
    result = pilot
    if args.verified_pilot:
        require(protected(args.verified_pilot) == encode(pilot), "Unverified single-DOI control")
        result = population(args.root, roster, pilot, record)
    body = encode(result)
    publish(args.out, body)
    require(protected(args.out) == body, "Published bytes changed")
    print(digest(body))


if __name__ == "__main__":
    main()
