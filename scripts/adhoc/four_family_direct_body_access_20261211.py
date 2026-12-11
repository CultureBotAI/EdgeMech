"""Locate verified article bodies for the complete #843 field-citation table, 2026-12-11.

Read the pinned private source-field table and the December 10 two-host inventory.
Write a private case-to-DOI lookup with byte locators and per-family availability.
"""

import argparse
import gzip
import io
import json
from collections import defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_direct_field_population_20261211 import packed, protected
from bacdive_private_report_20261210 import publish
from compare_field_publication_access_by_host_20261210 import HOSTS, ROSTER, validate_holdings
from compare_three_family_field_holdings_20261210 import COMPILATION, measured_bodies, summarize
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FIELD = ("bacdive-direct-field-population-20261211/verified/ordinal-field-citations.jsonl.gz",
         "928041d9083f19142e3281375f46ff012af5dadb793751f1874c86118b6f900e")
HOLDINGS = ("library-bacdive-availability-2300-20261210/bound-full.json",
            "3bc1a751962c07ca8cae314c116f8d0812f3e32cb2361b3234fcbf76ca30ef9d")
THREE = ("library-bacdive-availability-2300-20261210/three-full.json",
         "45fa72eb41f8a302fd4b0e441ce91a51cfc8a6b6ac1d5a31d075b8c58a3cdbbd")
KEYS = ("all-bacdive-doi-locators/roster-full/typed-doi-keys.txt.gz", ROSTER)
EXPECTED = {"deposit": 151995, "gram": 15615, "motility": 14422, "shape": 15576}


def cases(blob, ordinal=None):
    """Read only the immediate field DOI namespace, preserving occurrence identity."""
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as records:
        for line in records:
            item = json.loads(line)
            if ordinal is not None and item["ordinal"] != ordinal:
                continue
            keys = set(item["direct_dois"])
            require(keys == {doi for _, _, doi in item["field_to_reference_item_and_doi"] if doi},
                    "Direct DOI set differs from the field references")
            yield item["transform"], (item["ordinal"], item["occurrence_id"], item["row_sha256"], keys, [])


def report(selected, resources, roster):
    families = defaultdict(list)
    bindings = []
    keys = set()
    for family, row in selected:
        families[family].append(row)
        ordinal, occurrence, row_hash, direct, _ = row
        if direct:
            bindings.append({"ordinal": ordinal, "occurrence_id": occurrence, "row_sha256": row_hash,
                             "family": family, "literal_dois": sorted(direct)})
            keys.update(direct)
    require(keys <= roster, "Field DOI outside the measured roster")
    bodies = {}
    for doi in sorted(keys):
        hosts = measured_bodies(doi, resources)
        if any(hosts.values()):
            bodies[doi] = hosts
    rows = [row for group in families.values() for row in group]
    require(len(rows) == len({r[0] for r in rows}) == len({r[1] for r in rows}), "Repeated original")
    family_totals = {family: summarize(group, bodies) for family, group in families.items()}
    return {"inputs": dict((FIELD, HOLDINGS, THREE, KEYS)), "compilation_doi": COMPILATION,
            "family_summary": family_totals, "combined": summarize(rows, bodies),
            "all_literal_field_dois_have_body": {
                host: sum(all(bodies.get(doi, {}).get(host) for doi in row["literal_dois"]) for row in bindings)
                for host in HOSTS},
            "direct_field_bindings": bindings, "body_records_by_literal_doi": bodies,
            "scientific_assessments_added": 0}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--pilot-ordinal", type=int, required=True)
    cli.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    fields = checked_file(args.root / FIELD[0], FIELD[1])
    holdings = json.loads(checked_file(args.root / HOLDINGS[0], HOLDINGS[1]))
    previous = json.loads(checked_file(args.root / THREE[0], THREE[1]))
    roster = set(gzip.decompress(checked_file(args.root / KEYS[0], KEYS[1])).decode().splitlines())
    require(len(roster) == 84671, "Incomplete measured DOI roster")
    validate_holdings(holdings)
    resources = holdings["resources"]
    pilot = report(cases(fields, args.pilot_ordinal), resources, roster)
    require(pilot["combined"]["originals"] == 1 and pilot["direct_field_bindings"] and
            pilot["direct_field_bindings"][0]["family"] == "deposit" and
            all(pilot["all_literal_field_dois_have_body"].values()), "Expected one deposit with a cited body on both hosts")
    output = packed(encoded(pilot), 6)
    if args.verified_pilot:
        require(protected(args.verified_pilot) == output, "The saved pilot differs")
        full = report(cases(fields), resources, roster)
        for family, count in EXPECTED.items():
            require(full["family_summary"][family]["originals"] == count, "Incomplete field family")
        require(full["combined"]["originals"] == sum(EXPECTED.values()), "Unexpected population")
        for family in ("gram", "shape", "motility"):
            require(json.loads(encoded(full["family_summary"][family])) == previous["family_summary"][family],
                    "Three-family holdings comparison differs from its saved report")
        require([r for r in full["direct_field_bindings"] if r["ordinal"] == args.pilot_ordinal]
                == pilot["direct_field_bindings"], "Pilot occurrence differs in the population")
        require(all(full["body_records_by_literal_doi"][k] == v for k, v in pilot["body_records_by_literal_doi"].items()),
                "Pilot holdings differ in the population")
        full["verified_pilot_sha256"] = digest(output)
        output = packed(encoded(full), 6)
    publish(args.out, output, allow_identical=True)


if __name__ == "__main__":
    main()
