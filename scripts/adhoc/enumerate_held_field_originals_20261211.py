"""Replay the #873 held DOI incidences against field sources and frozen scheduling controls, 2026-12-11."""

import argparse
import json
from collections import Counter
from pathlib import Path

import bacdive_nine_family_source_union_20261211 as nine
from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

HELD = (
    "bacdive-nine-family-held-field-sources-20261211/full.json",
    "c9b0dfef08f3ff85f53d6fb377fe7d21e12f4fbdcff2018b7fdcf8b260d0ade1",
)
LEDGER = (
    "task93-census-221-20261211/exact-712.tsv",
    "7bc60d7c614af630d2f95890b2f99e0654820e15dd723f020bb4ef32b8088547",
)
BASE = (
    "pr410-private-scheduling-202-20261211/pr410-intrinsic.ordinals",
    "4947ecd89619bd59747cb96b9cbe5137aa5493daccc421ff507374d9714cc467",
)
EXTRA = (
    "pr410-recent-intake-snapshot-20261211/skip-ordinals.txt",
    "935d8a15e879e2e140a87f25191eca28bee819f743e1e26ea95ba47133160b1e",
)
FROZEN = (
    "m5-prospective-calibration-213-readonly/package215-02-identity-only.txt",
    "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2",
)
ID = ("ordinal", "occurrence_id", "row_sha256")
PILOT_IDENTITY_SHA256 = "7fb71a65fd2593dd00373d6f07e33e3b434c0185cf659a16e432a5e37031a8ee"


def scheduling(root):
    read = nine.seven.read
    ledger = {}
    for line in read(root, LEDGER).decode().splitlines():
        ordinal, urn, sha, role = line.split("\t")
        ledger[int(ordinal)] = (urn, sha, role)
    base, extra = [set(map(int, read(root, source).splitlines())) for source in (BASE, EXTRA)]
    frozen = set(read(root, FROZEN).decode().splitlines())
    require(
        len(ledger) == 712
        and len(base) == 475
        and len(extra) == 249
        and len(base | extra) == 724
        and len(frozen) == 10,
        "Scheduling enrollment differs",
    )
    return ledger, base | extra, frozen


def four_rows(root, keys):
    for row in nine.seven.lines(root, nine.seven.FOUR):
        selected = set(row["direct_dois"]) & keys
        for doi in sorted(selected):
            matches = [
                {"field": field, "reference_item": item}
                for field, item, key in row["field_to_reference_item_and_doi"]
                if key == doi
            ]
            require(matches, "Missing field-to-item witness")
            yield doi, row["transform"], row, matches


def activity_rows(root, keys):
    for record in nine.seven.lines(root, nine.seven.ACTIVITY):
        for row in record["originals"]:
            direct, _, _ = nine.seven.candidates(row)
            for doi in sorted(direct & keys):
                (candidate,) = row["candidates"]
                matches = []
                for binding in candidate["reference_bindings"]:
                    for item in binding["candidate_items"]:
                        entry = record["citation_items"][item]
                        for pointer, _, key in entry["dois"]:
                            if key == doi:
                                matches.append(
                                    {
                                        "record_index": record["record_index"],
                                        "source_class": row["source_class"],
                                        "source": candidate["source"],
                                        "position": candidate["position"],
                                        "reference_id": binding["reference_id"],
                                        "reference_item": item,
                                        "doi_pointer": pointer,
                                    }
                                )
                require(matches, "Single candidate lacks its DOI item")
                yield doi, "activity", row, matches


def taxid_rows(root, keys):
    doc = nine.compressed(root, nine.TAXID)
    for row in doc["originals"]:
        selected = set.union(*nine.taxid_fields(row).values()) & keys
        if not selected:
            continue
        record = doc["raw_records"][str(row["record_index"])]
        require(record["bacdive_id"] == row["bacdive_id"], "Different TaxID source record")
        for doi in sorted(selected):
            matches = []
            for group, indices, pointer in (
                ("classification", "exact_species_indices", "species_pointer"),
                ("numeric", "exact_numeric_indices", "id_pointer"),
            ):
                for index in row[indices]:
                    field = record[group][index]
                    for link in field["links"]:
                        if link["resolution"] != "unique":
                            continue
                        for entry in link["entries"]:
                            for reference_index in entry["doi_indices"]:
                                source = record["record_doi_inventory"][reference_index]
                                if source["doi"] == doi:
                                    matches.append(
                                        {
                                            "role": group,
                                            "field": field[pointer],
                                            "reference_pointer": link["pointer"],
                                            "reference_item": entry["pointer"],
                                            "doi_pointer": source["pointer"],
                                        }
                                    )
            require(matches, "TaxID field lacks its own source item")
            yield doi, "taxid", row, matches


def result(root, held, controls, pilot_key=None):
    keys = {pilot_key} if pilot_key is not None else set(held)
    ledger, skip, frozen = controls
    census_urns = {row[0] for row in ledger.values()}
    census_hashes = {row[1] for row in ledger.values()}
    expected = Counter(
        {
            (key, family): count
            for key in keys
            for family, count in held[key]["direct_or_single_by_family"].items()
        }
    )
    streams = [four_rows(root, keys)]
    if pilot_key is None:
        streams.extend([activity_rows(root, keys), taxid_rows(root, keys)])
    incidence = []
    seen = set()
    counts = Counter()
    identities = {}
    for stream in streams:
        for doi, family, row, bindings in stream:
            ordinal, urn, sha = (row[k] for k in ID)
            require((doi, ordinal) not in seen, "Repeated DOI-original incidence")
            require(
                identities.setdefault(ordinal, (urn, sha, family)) == (urn, sha, family),
                "Conflicting physical identity",
            )
            seen.add((doi, ordinal))
            counts[doi, family] += 1
            role = ledger.get(ordinal)
            if role or urn in census_urns or sha in census_hashes:
                require(role is not None and role[:2] == (urn, sha), "Ledger identity differs")
            incidence.append(
                {
                    **dict(zip(ID, (ordinal, urn, sha), strict=True)),
                    "doi": doi,
                    "family": family,
                    "field_witnesses": bindings,
                    "ledger_role": role[2] if role else None,
                    "on_pr410_skip": ordinal in skip,
                    "in_frozen_ten": urn in frozen,
                }
            )
    require(counts == expected, "Physical DOI-original incidences differ from #873")
    return sorted(incidence, key=lambda r: (r["doi"], r["ordinal"]))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    cli.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    held_path = args.root / HELD[0]
    report = json.loads(checked_file(held_path, HELD[1]))
    held = report["sources"]
    control = json.loads(
        checked_file(held_path.with_name("pilot.json"), report["verified_pilot_sha256"])
    )
    (pilot_key,) = control["sources"]
    require(held.get(pilot_key) == control["sources"][pilot_key], "Private source control differs")
    controls = scheduling(args.root)
    rows = result(args.root, held, controls, pilot_key)
    require(
        len(rows) == 1 and digest(encoded([rows[0][key] for key in ID])) == PILOT_IDENTITY_SHA256,
        "Control physical identity differs",
    )
    pins = dict([HELD, LEDGER, BASE, EXTRA, FROZEN, nine.seven.FOUR])
    one = encoded({"inputs": pins, "rows": rows, "scientific_assessments_added": 0})
    if args.verified_pilot is None:
        raw = one
    else:
        require(nine.protected(args.verified_pilot) == one, "Persisted pilot differs")
        all_rows = result(args.root, held, controls)
        require([r for r in all_rows if r["doi"] == pilot_key] == rows, "Expanded control differs")
        raw = encoded(
            {
                "inputs": dict([*pins.items(), nine.seven.ACTIVITY, nine.TAXID]),
                "rows": all_rows,
                "verified_pilot_sha256": digest(one),
                "scientific_assessments_added": 0,
            }
        )
    publish(args.out, raw, allow_identical=True)
    print(digest(raw))


if __name__ == "__main__":
    main()
