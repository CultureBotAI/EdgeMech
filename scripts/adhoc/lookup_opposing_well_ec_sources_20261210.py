"""Look up original EC occurrences and their citation owners in retained #573/#577 outputs.

Inputs are the original citation queue, the complete candidate's source projection and
two native edge tables. Output is a private DOI/PMID roster; no transform runs. 2026-12-10.
"""

import argparse
import csv
import gzip
import io
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_bacdive_citation_20261208 import encoded, save_once  # noqa: E402
from replay_opposing_well_cohort_20261210 import (  # noqa: E402
    EC,
    KIT,
    NAP,
    PREFIX,
    QUEUE,
    SIGNS,
    checked,
    digest,
    replay,
    require,
)

FULL = "100b32d938454dce9b2d6f9ec106c847d9a8c1a4fc1f5869cc91be965f589b5d"
SELECTORS = "ebc023cab061be7bc7ebd7a8f304abcfd27597388b840748c410429bd359073e"


def signed_ec(path, expected):
    data = path.read_bytes()
    header, *rows = data.splitlines(keepends=True)
    require(
        len(rows) == expected["rows"]
        and digest(header + b"".join(sorted(rows))) == expected["sorted_rows_sha256"],
        "Native edge multiset differs from #577",
    )
    result = defaultdict(set)
    for row in csv.DictReader(io.StringIO(data.decode()), delimiter="\t"):
        if row["subject"].startswith(PREFIX) and row["object"] == EC:
            bid = int(row["subject"].removeprefix(PREFIX))
            require(
                row["predicate"] in SIGNS.values() and row["predicate"] not in result[bid],
                "Unexpected signed EC identity or multiplicity",
            )
            result[bid].add(row["predicate"])
    return result


def owner(refs, ref_id, mentions):
    matches = [r for r in refs if r["@id"] == ref_id]
    require(len(matches) == 1, "Missing or ambiguous source owner")
    entry = matches[0]
    return {
        "reference_id": ref_id,
        "title_or_catalogue": entry.get("title") or entry.get("catalogue"),
        "doi_or_url_literal": entry.get("doi/url"),
        "raw_pmid": entry.get("pubmed"),
        "typed_reference_dois": [
            m
            for m in mentions
            if m["role"] == "reference_doi" and str(m["reference_id"]) == str(ref_id)
        ],
    }


def original_row(projected, original, direct, candidate):
    bid = original["bacdive_id"]
    fields = projected["Physiology and metabolism"]
    panel = fields[KIT]
    sign = panel[NAP]
    (well,) = [o for o in original["occurrences"] if o["role"] == "well_12"]
    (ec,) = [o for o in original["occurrences"] if o["role"] == "ec" and o["sign"] == sign]
    require(
        well["sign"] == sign and ec["scope"] == "eligible" and well["scope"] == "eligible",
        "Wrong original EC or well sign",
    )
    present = SIGNS[sign] in direct.get(bid, set())
    require(
        present == (SIGNS[sign] in candidate.get(bid, set())), "Direct and combined EC disagree"
    )
    refs, mentions = projected["Reference"], original["record_doi_mentions"]
    panel_refs = original["panel_references"]
    require(len(panel_refs) == 1 and panel_refs[0]["raw"] == panel["@ref"], "Wrong panel reference")
    matching = []
    for index, enzyme in enumerate(fields["enzymes"]):
        if enzyme["ec"] != "3.1.3.1" or enzyme["activity"] != sign:
            continue
        matching.append(
            {
                "projected_enzyme_index": index,
                "value": enzyme.get("value"),
                "activity": sign,
                "owner": owner(refs, enzyme["@ref"], mentions),
            }
        )
    require(bool(matching) == present, "Signed source entries do not reproduce the native EC")
    return {
        "bacdive_id": bid,
        "raw_record_index": original["raw_record_index"],
        "original_ec": ec,
        "original_well_12": well,
        "opposite_ec_retained": present,
        "panel_references": panel_refs,
        "panel_owner": owner(refs, panel["@ref"], mentions),
        "competing_enzyme_entries": matching,
        "record_doi_mentions": mentions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("queue", "replay", "selectors", "out"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--canary", action="store_true")
    parser.add_argument("--accepted-canary", type=Path)
    parser.add_argument("--canary-sha256")
    args = parser.parse_args()
    os.umask(0o077)
    selectors = json.loads(checked(args.selectors, SELECTORS))
    prior = json.loads(checked(args.replay / "result.json", FULL))
    originals = json.loads(gzip.decompress(checked(args.queue, QUEUE)))["records"]
    raw = json.loads((args.replay / "fixed-new/raw/bacdive_strains.json").read_bytes())
    require(
        digest(encoded(raw)) == prior["source"]["selected_projection_sha256"],
        "Retained projected raw fields differ",
    )
    by_id = {r["General"]["BacDive-ID"]: r for r in raw}
    require(len(by_id) == len(raw) == len(originals) == 3206, "Wrong record membership")
    direct, candidate = (
        signed_ec(
            args.replay / arm / "transformed/bacdive/edges.tsv",
            prior["native_output"][arm]["edges"],
        )
        for arm in ("fixed-direct", "fixed-new")
    )
    accepted = None
    if not args.canary:
        require(
            args.accepted_canary and args.canary_sha256,
            "A checked real one-record canary is required",
        )
        accepted = json.loads(checked(args.accepted_canary, args.canary_sha256))
        require(
            accepted["canary"]
            and len(accepted["records"]) == 1
            and accepted["records"][0]["bacdive_id"] == selectors["canary"],
            "Wrong accepted pilot",
        )
    records, controls = [], []
    for original in originals:
        bid = original["bacdive_id"]
        if args.canary and bid != selectors["canary"]:
            continue
        row = original_row(by_id[bid], original, direct, candidate)
        if row["opposite_ec_retained"]:
            records.append(row)
        if bid in selectors["excluded"]:
            controls.append(row)
    records.sort(key=lambda r: r["original_ec"]["ordinal"])
    require(
        len(records) == (1 if args.canary else 282)
        and len({r["original_ec"]["occurrence_id"] for r in records}) == len(records),
        "Unexpected retained original EC population",
    )
    if accepted:
        require(
            accepted["records"][0] in records
            and len(controls) == 2
            and not any(r["opposite_ec_retained"] for r in controls),
            "Pilot or exclusions changed",
        )
    owners = Counter()
    for row in records:
        for ref_id in {e["owner"]["reference_id"] for e in row["competing_enzyme_entries"]}:
            owners[ref_id] += 1
    summary = {
        "originals": len(records),
        "distinct_record_doi_keys": len(
            {m["normalized_doi"] for r in records for m in r["record_doi_mentions"]}
        ),
        "distinct_bibliography_and_reference_keys": len(
            {
                m["normalized_doi"]
                for r in records
                for m in r["record_doi_mentions"]
                if m["role"] != "record_doi"
            }
        ),
        "record_mentions_by_role": dict(
            Counter(m["role"] for r in records for m in r["record_doi_mentions"])
        ),
        "with_direct_panel_doi": sum(
            bool(r["panel_owner"]["typed_reference_dois"]) for r in records
        ),
        "with_competing_enzyme_ref_doi": sum(
            any(e["owner"]["typed_reference_dois"] for e in r["competing_enzyme_entries"])
            for r in records
        ),
        "record_incidence_by_competing_ref_id": owners,
    }
    data = encoded(
        {
            "sources": {"queue": QUEUE, "native": FULL},
            "canary": args.canary,
            "summary": summary,
            "records": records,
            "checked_exclusions": controls,
            "scientific_credit": 0,
        }
    )
    save_once(args.out, data)
    replay.read_private(args.out, data)
    print(digest(data))


if __name__ == "__main__":
    main()
