"""Join a frozen writer-locator cohort to immediate raw citation owners and the current residual.

EdgeMech #321, 2026-12-11. This offline reader compares whole source objects
without emitting their contents. It publishes aggregate attribution, the prior
public control's bibliographic coordinates, and an ordered membership digest.
"""

import argparse
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from audit_residual_bibliographic_locators_20261211 import (
    read_producer,
    read_release,
    select_roster,
)
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries
from verify_bacdive_doi_catalog_20261209 import reference_id
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require
from verify_retained_item_citation_20261211 import DIAGNOSTICS, PRODUCER, RELEASE, item_match

REVISION = "1408e7099d039026d7611c240938d8e177753406"
WRITERS = {
    "kg_microbe/transform_utils/bacdive/bacdive.py": "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e",
    "kg_microbe/transform_utils/bacdive/references.py": "6c27967a0587643faa460c161e12dfdff8616d480a6b27fa28c703b14e1617b9",
}
LOCATORS = ("released-doi-retained-diagnostic-361-20261211/full.json",
            "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0")
BASELINE = ("catalogue-level-one-source-ownership-20261211/full-final.json",
            "f2101257a20ea6871f544cf05e78c84d195aa9fadfd32088411cc7dd0fc53b57")
IN_MAP = ("bacdive-2000027-source-references-20261211/verified/DIAGNOSTIC-SOURCE.json",
          "076df592c6f45876097bb0f2c3aa4872feca9ad561b9aa71abc5747f44027fec")
CONTROL = 3267113


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"), ensure_ascii=False).encode()


def diagnostic_extent(root, repo):
    """Account for the entire retained diagnostic using only its existing line identities and emission flags."""
    known = json.loads(checked_file(root / LOCATORS[0], LOCATORS[1]))["rows"]
    outside = {r["retained_diagnostic_line"]: r["retained_diagnostic_row_sha256"] for r in known}
    within = json.loads(checked_file(root / IN_MAP[0], IN_MAP[1]))
    extra = within["diagnostic"]
    require(len(outside) == len(known) == 361 and extra["physical_line"] not in outside
            and extra["complete_file_sha256"] == DIAGNOSTICS, "Inconsistent historical scope")
    entries = checked_file(repo / "data/transformed/bacdive/chemical_identity_conflicts.jsonl", DIAGNOSTICS)
    states = Counter()
    for number, line in enumerate(entries.splitlines(True), 1):
        emitted = json.loads(line)["emitted"]
        if number in outside:
            require(emitted is True and digest(line) == outside[number], "Prior cohort line differs")
            states["current_residual_cohort"] += 1
        elif number == extra["physical_line"]:
            require(emitted is True and digest(line) == extra["row_sha256"], "Previously mapped line differs")
            states["outside_residual_already_mapped"] += 1
        else:
            require(emitted is False, "An additional emitted diagnostic requires separate scope")
            states["writer_marked_unemitted"] += 1
    require(states["current_residual_cohort"] == 361 and states["outside_residual_already_mapped"] == 1,
            "Missing expected diagnostic lines")
    return dict(status=dict(states), original_count=sum(states.values()), already_mapped_original=within["ordinal"],
                retained_diagnostic_sha256=DIAGNOSTICS, prior_in_map_receipt_sha256=IN_MAP[1])


def direct_item(index, record, diagnostic, locator):
    """Verify the original source item and its own reference without exporting source values."""
    if (type(record["General"]["BacDive-ID"]) is not int or record["General"]["BacDive-ID"] != diagnostic["record_id"]
            or diagnostic["record_position"] != index + 1):
        return "different_raw_record"
    value = record
    pointer = "/" + str(index)
    for part in diagnostic["source_path"]:
        pointer += "/" + str(part).replace("~", "~0").replace("/", "~1")
        if type(part) is int and isinstance(value, list) and 0 <= part < len(value):
            value = value[part]
        elif type(part) is str and isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return "absent_raw_position"
    if digest(pointer.encode()) != locator["owner_pointer_sha256"]:
        return "different_owner_pointer"
    if not isinstance(value, dict) or canonical(value) != canonical(diagnostic["source_record"]):
        return "different_raw_item"
    ref = value.get("@ref")
    if type(ref) is not int or ref != locator["numbered_reference_id"]:
        return "missing_or_different_immediate_reference"
    entries = [(p, e) for p, e in nested_entries(record, "Reference", "/" + str(index))
               if reference_id(e.get("@id")) == str(ref)]
    if len(entries) != 1:
        return "absent_or_ambiguous_numbered_reference"
    path, entry = entries[0]
    literal = entry.get("doi/url")
    if not isinstance(literal, str) or path + "/doi~1url" != locator["numbered_doi_pointer"]:
        return "different_numbered_item"
    key = literal.strip().casefold()
    for prefix in ("https://dx.doi.org/", "http://dx.doi.org/", "https://doi.org/", "http://doi.org/", "doi:"):
        if key.startswith(prefix):
            key = key[len(prefix):]
            break
    return "exact_raw_item_and_immediate_numbered_doi" if key == locator["doi"] else "different_literal_doi"


def investigate(root, repo, one):
    before = json.loads(checked_file(root / BASELINE[0], BASELINE[1]))
    require((before["after_mapped"], before["after_residual"], before["newly_mapped_in_predecessor_residual"])
            == (4266542, 252244, 20574), "Wrong prior coverage")
    for name, expected in WRITERS.items():
        source = subprocess.check_output(["git", "-C", str(repo), "show", REVISION + ":" + name])
        require(digest(source) == expected, "Changed historical writer")
    previous = json.loads(checked_file(root / LOCATORS[0], LOCATORS[1]))["rows"]
    lookup = {r["ordinal"]: r for r in previous}
    selected = select_roster(root)
    require(len(lookup) == len(previous) == 361 and selected.keys() == lookup.keys(), "Wrong residual intersection")
    if one:
        selected = {CONTROL: selected[CONTROL]}
    physical = read_release(repo / "data/merged/20260929/merged-kg_edges.tsv", selected)
    producer = read_producer(repo / "data/transformed/bacdive/edges.tsv", physical)
    lines = checked_file(repo / "data/transformed/bacdive/chemical_identity_conflicts.jsonl", DIAGNOSTICS).splitlines(True)
    positions = defaultdict(list)
    for ordinal, released in physical.items():
        loc = lookup[ordinal]
        # The prior 20,574 additions were exclusively in this predicate.
        require(released["predicate"] != "biolink:has_attribute" and released["primary_knowledge_source"] == "infores:bacdive"
                and loc["row_sha256"] == selected[ordinal]["row_sha256"]
                and loc["doi"] == selected[ordinal]["doi"] and loc["status"] == "matched_item_reference_doi",
                "Different physical evidence or overlap with the catalogue update")
        hits, sha = producer[ordinal]
        require(hits == [loc["producer_line"]] and sha == loc["producer_row_sha256"], "Producer attribution differs")
        n = loc["retained_diagnostic_line"]
        require(type(n) is int and 1 <= n <= len(lines), "Bad diagnostic locator")
        _, sha, item = item_match(released, loc["doi"], lines[n - 1])
        require(sha == loc["retained_diagnostic_row_sha256"], "Changed diagnostic")
        positions[item["record_position"] - 1].append((ordinal, loc, item))
    outcomes = {}
    for index, record in iter_records(repo / "data/raw/bacdive_strains.json"):
        for ordinal, loc, item in positions.get(index, ()):
            outcomes[ordinal] = direct_item(index, record, item, loc)
    require(outcomes.keys() == selected.keys(), "Raw source cohort incomplete")
    confirmed = {n for n, state in outcomes.items() if state == "exact_raw_item_and_immediate_numbered_doi"}
    control = lookup[CONTROL]
    require(CONTROL in confirmed, "The original did not establish its immediate raw source")
    membership = hashlib.sha256()
    for n in sorted(confirmed):
        r = lookup[n]
        membership.update(encode([n, r["row_sha256"], r["retained_diagnostic_row_sha256"],
                                  r["owner_pointer_sha256"], r["numbered_doi_pointer"], r["doi"]]))
    result = dict(control={k: control[k] for k in ("ordinal", "row_sha256", "producer_row_sha256", "owner_pointer_sha256",
                                                    "numbered_reference_id", "numbered_doi_pointer", "doi")},
                  selected=len(selected), status=dict(Counter(outcomes.values())),
                  overlap_with_last_20574=0, distinct_direct_dois=len({lookup[n]["doi"] for n in confirmed}),
                  authenticated_inputs={"published_locators": LOCATORS[1], "prior_coverage": BASELINE[1],
                                        "raw": RAW_SHA, "release": RELEASE, "producer": PRODUCER,
                                        "retained_diagnostic": DIAGNOSTICS, "historical_source": WRITERS},
                  confirmed_membership_sha256=membership.hexdigest())
    if not one:
        result.update(newly_accounted=len(confirmed), after_mapped=before["after_mapped"] + len(confirmed),
                      after_residual=before["after_residual"] - len(confirmed))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "full"))
    for option in ("root", "repo", "out"):
        cli.add_argument("--" + option, required=True, type=Path)
    args = cli.parse_args()
    pilot = encode(investigate(args.root, args.repo, True))
    pilot_path = args.out / "pilot.json"
    if args.phase == "pilot":
        publish(pilot_path, pilot, allow_identical=True)
    else:
        require(protected(pilot_path) == pilot, "Saved one-original source check differs")
        result = investigate(args.root, args.repo, False)
        require(encode(result["control"]) == encode(json.loads(pilot)["control"]), "Control differs in full cohort")
        publish(args.out / "full.json", encode(result), allow_identical=True)
        publish(args.out / "diagnostic-extent.json", encode(diagnostic_extent(args.root, args.repo)), allow_identical=True)
