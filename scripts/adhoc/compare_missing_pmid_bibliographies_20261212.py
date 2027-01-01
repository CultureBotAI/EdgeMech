"""Locate DOI-equal external bibliography items for released missing-PMID references.

EdgeMech #1461, 2026-12-12. Inputs: the sealed per-original comparison and
complete typed native position roster. Run "pilot" then "full" in one output
directory. Both retain every eligible external item pointer and its raw PMID fields.
"""

import argparse
import csv
import gzip
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from compare_release_reference_pmids_20261212 import (
    AUTHORIZED,
    POSITION_PATH,
    compact,
    data,
    gz_text,
    reference_key,
    table,
)
from prepare_bacdive_citation_20261208 import digest, save_once
from verify_bacdive_citation_sidecars_20261208 import require

ORIGINAL_PATH = "released-citation-pmid-positions-780-20261212/originals.tsv.gz"
ORIGINAL_SHA = "c79016e2450b3ae15a04ba29b64e243e236e56d7c44c7ed12e03610279a1c786"
CONTROL = "5984729"
CONTROL_DOI = "10.1099/ijsem.0.003723"
PILOT_PINS = {
    "pilot.tsv": "b4e4fbf2615fa12a1ce09c4c55faebb805160528a0b1d1ade64f6c2a99624407",
    "pilot-bibliography.tsv": "50e498d88be6daaa471e9fea2545a23f0e15b3f441098cd19d8212a9fea3f18b",
}


def missing_originals(blob, pilot):
    with gz_text(blob) as source:
        for row in csv.DictReader(source, delimiter="\t"):
            if row["original_pair_status"] != "missing_pmid" or (
                pilot and row["ordinal"] != CONTROL
            ):
                continue
            items = json.loads(row["numbered_item_evidence"])
            require(
                len(items) == 1
                and row["compatible_numbered_items"] == "1"
                and row["original_med_status"] == "missing_pmid"
                and row["key_has_numbered_pmid"] == "0",
                "Expected the pinned cohort of single missing numbered owners",
            )
            item = items[0]
            record = item["pointer"].split("/")[1]
            reference_key(item["pointer"], item["reference_id"], record)
            require(
                item["pair_status"] == "missing_pmid"
                and not item["pmid_fields"]
                and not item["valid_pmids"]
                and not item["med"],
                "Numbered PMID fields disagree with the missing disposition",
            )
            yield {
                **{
                    k: row[k]
                    for k in ("ordinal", "occurrence_id", "row_sha256", "doi", "census_780_role")
                },
                "record_index": record,
                "bacdive_id": str(item["bacdive_id"]),
                "numbered_item_pointer": item["pointer"],
                "numbered_reference_id": item["reference_id"],
                "numbered_pair_status": item["pair_status"],
            }


def bibliography(blob, targets):
    by_doi = defaultdict(dict)
    with gz_text(blob) as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            doi, pointer = row["doi"], row["item_pointer"]
            if (
                doi not in targets
                or row["role"] != "bibliography_doi"
                or row["pair_status"] not in AUTHORIZED
            ):
                continue
            record = row["record_index"]
            pmids = json.loads(row["valid_pmids_json"])
            require(
                re.fullmatch(
                    r"/(?:0|[1-9]\d*)/External links/literature(?:/(?:0|[1-9]\d*))?", pointer
                )
                and pointer.split("/")[1] == record
                and row["doi_pointer"] == pointer + "/DOI"
                and row["bacdive_id"].isdigit()
                and isinstance(pmids, list)
                and bool(pmids)
                and all(isinstance(p, str) and re.fullmatch(r"[1-9]\d*", p) for p in pmids)
                and isinstance(json.loads(row["pmid_fields_json"]), dict)
                and bool(json.loads(row["pmid_fields_json"])),
                "Missing or inconsistent external bibliography identity",
            )
            proof = {
                k: row[k]
                for k in (
                    "record_index",
                    "bacdive_id",
                    "doi_pointer",
                    "pmid_fields_json",
                    "valid_pmids_json",
                    "pair_status",
                    "resource_type",
                )
            }
            position = [row["raw_doi_token"], int(row["start_char"]), int(row["end_char"])]
            seen, tokens = by_doi[doi].setdefault(pointer, (proof, []))
            require(
                proof == seen and position not in tokens, "Inconsistent or repeated DOI position"
            )
            tokens.append(position)
    return by_doi


def comparison(original, items):
    local, other = [], []
    for pointer, (proof, _) in sorted(items.items()):
        same = original["record_index"] == proof["record_index"]
        require(same == (original["bacdive_id"] == proof["bacdive_id"]), "Record identity differs")
        (local if same else other).append(pointer)
    category = "same_record" if local else "other_records_only" if other else "nowhere"
    qualifying_pmids = sorted(
        {p for ptr in local or other for p in json.loads(items[ptr][0]["valid_pmids_json"])}
    )
    return {
        **original,
        "bibliography_class": category,
        "same_record_items": len(local),
        "other_record_items": len(other),
        "same_record_pointers": compact(local),
        "other_record_pointers": compact(other),
        "qualifying_bibliography_pmids": compact(qualifying_pmids),
    }


def run(root, out, phase):
    pilot = phase == "pilot"
    if not pilot:
        for name, expected in PILOT_PINS.items():
            require(digest((out / name).read_bytes()) == expected, "Saved pilot digest differs")
    blob = (root / ORIGINAL_PATH).read_bytes()
    require(digest(blob) == ORIGINAL_SHA, "Per-original source digest differs")
    originals = list(missing_originals(blob, pilot))
    targets = {r["doi"] for r in originals}
    require(
        len(originals) == len({r["ordinal"] for r in originals}) == (1 if pilot else 38568)
        and len(targets) == (1 if pilot else 812),
        "Missing cohort differs",
    )
    external = bibliography(data(root, POSITION_PATH), targets)
    rows = [comparison(o, external.get(o["doi"], {})) for o in originals]
    witnesses = [
        {
            "doi": doi,
            "bibliography_item_pointer": ptr,
            **proof,
            "doi_token_positions": compact(tokens),
        }
        for doi in sorted(external)
        for ptr, (proof, tokens) in sorted(external[doi].items())
    ]
    control = next(r for r in rows if r["ordinal"] == CONTROL)
    require(
        control["doi"] == CONTROL_DOI
        and control["numbered_item_pointer"] == "/90241/Reference/4"
        and control["numbered_reference_id"] == "69496"
        and control["bacdive_id"] == "167268"
        and json.loads(control["same_record_pointers"]) == ["/90241/External links/literature"]
        and json.loads(control["other_record_pointers"]) == ["/56404/External links/literature/1"]
        and all(
            json.loads(proof["valid_pmids_json"]) == ["31535968"]
            for proof, _ in external[CONTROL_DOI].values()
        ),
        "Real paired external bibliography control differs",
    )
    canary = {
        "pilot.tsv": table([control]),
        "pilot-bibliography.tsv": table([r for r in witnesses if r["doi"] == CONTROL_DOI]),
    }
    for name, payload in canary.items():
        require(digest(payload) == PILOT_PINS[name], "Recomputed real pilot differs")
        if pilot:
            save_once(out / name, payload)
        else:
            require((out / name).read_bytes() == payload, "Saved pilot differs")
    if pilot:
        return
    summary = []
    for category in ("same_record", "other_records_only", "nowhere"):
        selected = [r for r in rows if r["bibliography_class"] == category]
        summary.append(
            {
                "class": category,
                "originals": len(selected),
                "distinct_dois": len({r["doi"] for r in selected}),
                "qualifying_distinct_pmids": len(
                    {p for r in selected for p in json.loads(r["qualifying_bibliography_pmids"])}
                ),
                "same_record_original_item_pairs": sum(r["same_record_items"] for r in selected),
                "other_record_original_item_pairs": sum(r["other_record_items"] for r in selected),
                "exact_780": sum(bool(r["census_780_role"]) for r in selected),
            }
        )
    bounds = {
        "originals": len(rows),
        "distinct_works": len(targets),
        "paired_bibliography_works": len(external),
        "paired_bibliography_items": len(witnesses),
        "distinct_bibliography_pmids": len(
            {p for w in witnesses for p in json.loads(w["valid_pmids_json"])}
        ),
        "works_in_multiple_classes": sum(
            n > 1
            for n in Counter(
                d for _, d in {(r["bibliography_class"], r["doi"]) for r in rows}
            ).values()
        ),
        "classes": summary,
    }
    save_once(out / "originals.tsv.gz", gzip.compress(table(rows), mtime=0))
    save_once(out / "bibliography-items.tsv", table(witnesses))
    save_once(out / "summary.json", (json.dumps(bounds, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.root, args.out, args.phase)
