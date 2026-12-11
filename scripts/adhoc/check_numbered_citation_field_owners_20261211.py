"""Trace exact numbered bibliography items to retained release candidates, 2026-12-11.

Inputs: pinned local bibliographic identities and field-citation maps. Output: a
private control or a finite ordinal/digest/position-count report. Companion to #1020.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import ACTIVITY, FOUR, OBSERVATION, lines
from compare_release_doi_field_candidates_20261211 import sources
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CONTROL = 6684562
CONTROL_ITEM = "/2439/Reference/4"
LEGACY = (
    "legacy-aem-6684562-20261210/operator/LEGACY-URL-IDENTITY.json",
    "92ad278f7c198a53c15034f4d8b8561bb9231d5c1fc5d322ee875f6283c25c01",
)
SINGLETON = (
    "native-noid-citation-title-inventory-20261211/singleton-full.json",
    "43342a2d8124d2af90b5fb18d460eb13de13c1fc693139afde08088ac98c667a",
)
PMID_ONLY = (
    "pmid-only-item-source-crosswalk-20261211/full.json.gz",
    "a6855051a09cce48cf0a259f408fdb3c71bae99f1b50647120433cd28e7817d7",
)
MAPS = (
    "released-doi-field-candidate-join-20261211/MAP-INPUTS.sha256",
    "2b2a8a0dff935e0bca2c936bbeba849062ec9f2f0965d7243b9c6e1700cc3a2e",
)
POSITIVE = (
    "bacdive-positive-activity-citations-20261211/final/originals.jsonl.gz",
    "c32bc4c5bb0f407da524c77258f7e4acd94d14a3985e24767e7732dac2569d96",
)


def read(root, source):
    return checked_file(root / source[0], source[1])


def match_row(row, item, positions, exact, ambiguous=0, unresolved=False):
    return dict(
        ordinal=row["ordinal"],
        row_sha256=row["row_sha256"],
        citation_pointer=item,
        positions=positions,
        exact_item_positions=exact,
        ambiguous_item_positions=ambiguous,
        unresolved_position=unresolved,
    )


def four_match(row, item):
    if row["record_identity"] != "unique_record":
        return None
    positions = set(row["field_pointers"])
    linked = {pos for pos, ptr, _ in row["field_to_reference_item_and_doi"] if ptr == item}
    require(linked <= positions, "Unenrolled field position")
    if linked:
        return match_row(row, item, len(positions), len(linked))
    return None


def pilot(root):
    evidence = json.loads(read(root, LEGACY))
    require(
        evidence["raw_reference_id"] == 43428
        and evidence["raw_citation_pointer"] == CONTROL_ITEM
        and evidence["ordinal"] == CONTROL
        and evidence["bacdive_id"] == 2568,
        "Different independently retained control",
    )
    for row in lines(root, FOUR):
        if row["ordinal"] == CONTROL:
            require(
                row["row_sha256"] == evidence["edge_row_sha256"]
                and row["bacdive_id"] == evidence["bacdive_id"],
                "Different control identity",
            )
            match = four_match(row, CONTROL_ITEM)
            require(
                match and match["positions"] == match["exact_item_positions"] == 2,
                "Different two-position control",
            )
            return dict(row=match, source_sha256=FOUR[1], independent_sha256=LEGACY[1])
    raise ValueError("Control ordinal missing")


def targets(root):
    result = {}
    for ptr, detail in json.loads(read(root, SINGLETON))["details"].items():
        require(
            ptr == detail["item"] and ptr.startswith(f"/{detail['record_index']}/Reference/"),
            "Singleton identity mismatch",
        )
        result[detail["record_index"]] = (detail["record_id"], detail["reference_number"], ptr)
    require(sorted(v[1] for v in result.values()) == [43427, 43428, 43429], "Singleton set differs")
    ptr = "/63643/Reference/1"
    xwalk = json.loads(gzip.decompress(read(root, PMID_ONLY)))
    (item,) = [x for x in xwalk["rows"] if x["item_pointer"] == ptr]
    require(
        (item["bacdive_id"], item["raw_record_pointer"], item["pmid"], item["source_role"])
        == (140652, "/63643", "16529380", "reference"),
        "PMID item differs",
    )
    result[63643] = (140652, None, ptr)
    return result


def compact_match(row, ptr, number):
    exact = ambiguous = 0
    for position in row["candidates"]:
        matched = possible = False
        for binding in position["reference_bindings"]:
            items = binding["candidate_items"]
            if ptr in items:
                require(
                    number is None or str(number) == str(binding["reference_id"]),
                    "Reference number disagrees with matched item",
                )
                if items == [ptr]:
                    matched = True
                else:
                    possible = True
        exact += matched
        ambiguous += possible and not matched
    if exact or ambiguous:
        return match_row(
            row,
            ptr,
            len(row["candidates"]),
            exact,
            ambiguous,
            row["source_class"].startswith("unresolved"),
        )
    return None


def compact_sources(root):
    enrolled = {}
    for line in read(root, MAPS).decode().splitlines():
        sha, rel = line.split("  ", 1)
        require(rel.startswith("../"), "Unexpected map path")
        enrolled[rel[3:]] = sha
    require(len(enrolled) == 48 and enrolled == dict(sources(root).values()), "Map roster differs")
    enrolled.update([ACTIVITY, OBSERVATION, POSITIVE])
    return enrolled


def full(root, control):
    cases = targets(root)
    by_id = {record_id: ptr for record_id, _, ptr in cases.values()}
    hits = []
    for row in lines(root, FOUR):
        if row["bacdive_id"] in by_id:
            hit = four_match(row, by_id[row["bacdive_id"]])
            if hit:
                hits.append(hit)

    maps = compact_sources(root)
    for source in maps.items():
        for record in lines(root, source):
            target = cases.get(record["record_index"])
            if target:
                _, number, ptr = target
                for row in record["originals"]:
                    hit = compact_match(row, ptr, number)
                    if hit:
                        hits.append(hit)

    hits.sort(key=lambda hit: (hit["ordinal"], hit["citation_pointer"]))
    require(
        len({(x["ordinal"], x["citation_pointer"]) for x in hits}) == len(hits),
        "Repeated original and item across source maps",
    )
    require(
        [x for x in hits if x["ordinal"] == CONTROL] == [control["row"]],
        "Control disagrees in full enumeration",
    )
    counts = Counter(x["citation_pointer"] for x in hits)
    return dict(
        control_sha256=digest(encode(control)),
        identity_sha256=[SINGLETON[1], PMID_ONLY[1]],
        candidate_map_manifest_sha256=MAPS[1],
        map_sha256=dict([FOUR, *maps.items()]),
        counts={ptr: counts[ptr] for _, _, ptr in cases.values()},
        rows=hits,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    control = pilot(args.root)
    result = control
    if args.verified_pilot:
        require(protected(args.verified_pilot) == encode(control), "Saved control bytes differ")
        result = full(args.root, control)
    publish(args.out, encode(result))
    require(protected(args.out) == encode(result), "Private output readback differs")
    print(digest(encode(result)))


if __name__ == "__main__":
    main()
