"""Prepare a private single-paper acquisition roster from the signed Gram DOI inventory (#619), 2026-12-10.

Inputs are the frozen field inventory, raw BacDive, coverage cutoffs, and one
operator selection. Reopen one original before requesting all matching originals.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import private_read
from join_opposed_gram_references_20261210 import reference_key
from join_signed_gram_citations_20261210 import canonical, require
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    nested_entries,
    raw_accessions,
)

PINS = {
    "fields": "4a8f0943df2f24d299084edf1977b6012ad1b8c47388b54ff58d991a45693686",
    "baseline": "084d9eb552ad4f882ca082b8b05233571b690ee73cf4b5e4f9afd30c2095e8ce",
    "ledger": "4aa12021263b2bdda2f3f36a38c3fa3bbd957b3892e6d36e9648fd39800a73bb",
    "historical": "e3e3604140bcc143fa34367c96247476889b45c2d773f4678948d1c986c8df10",
    "frozen": "874fe809111c44fa6cb69b696b0c699bceba1f9b259571f235a4d5cfb9fc74d2",
    "m5": "b0a5403bead5fadd294dbceb30fca59214844591481f583d5a28ff9f28449119",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs(args):
    result = {}
    for key, pin in PINS.items():
        buf = getattr(args, key).read_bytes()
        require(sha(buf) == pin, "Wrong input: " + key)
        if key == "fields":
            buf = gzip.decompress(buf)
        result[key] = buf.decode().splitlines() if key in ("historical", "frozen") else json.loads(buf)
    return result


def bound_fields(record, row, doi):
    result = []
    for field in record["observations"][row["sign"]]:
        for binding in field["bindings"]:
            if binding["resolution"] != "unique":
                continue
            item, = binding["items"]
            for mention in item["doi_mentions"]:
                if (mention["role"] == "reference_doi" and mention["normalized_doi"] == doi
                        and mention["reference_pointer"] == item["pointer"]):
                    result.append({"field_pointer": field["field_pointer"], "raw_value": field["raw_value"],
                                   "ref_field": field["reference_field"], "raw_ref": binding["raw_id"],
                                   "reference_pointer": item["pointer"], "same_item_pubmed": item["pubmed"],
                                   "mention": mention})
    return result


def raw_value(raw, index, pointer):
    parts = pointer.split("/")
    require(parts[:2] == ["", str(index)], "Pointer is outside the enrolled raw record")
    value = raw
    for encoded in parts[2:]:
        key = encoded.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def check_source(raw, index, case, doi):
    for field in case["unique_field_reference_dois"]:
        require(raw_value(raw, index, field["field_pointer"]) == field["raw_value"], "Observation changed")
        owners = raw_value(raw, index, field["ref_field"])
        owners = owners if isinstance(owners, list) else [owners]
        ref_id = reference_key(field["raw_ref"])
        require(ref_id is not None and ref_id in [reference_key(owner) for owner in owners], "Wrong raw field owner")
        ref = raw_value(raw, index, field["reference_pointer"])
        require(reference_key(ref["@id"]) == ref_id, "Different raw reference")
        mention = field["mention"]
        literal = raw_value(raw, index, mention["pointer"])
        require(literal[mention["start_char"]:mention["end_char"]] == mention["raw_token"], "Wrong DOI span")
    siblings = []
    for mention in case["all_record_doi_mentions"]:
        if mention["role"] != "bibliography_doi" or mention["normalized_doi"] != doi:
            continue
        parent = mention["pointer"].rsplit("/", 1)[0]
        item = raw_value(raw, index, parent)
        siblings.append({"doi_pointer": mention["pointer"],
                         "pmid_fields": {parent + "/" + key: item[key] for key in ("Pubmed-ID", "pubmed") if key in item}})
    case["same_paper_bibliography_items"] = siblings


def run(args):
    data = inputs(args)
    selection_bytes = private_read(args.selection)
    selection = json.loads(selection_bytes)
    doi = selection["doi"]
    pilot = selection["canary_ordinal"]
    authored = {r["occurrence_id"] for key in ("baseline", "ledger") for r in data[key]["rows"]}
    historic = {r.split("\t")[1] for r in data["historical"]}
    frozen = set(data["frozen"])
    require((len(authored), len(historic), len(frozen)) == (143, 488, 10), "Wrong exclusion cutoff")
    host = data["m5"]
    require(host["host"] == "m5" and host["selected_roster_keys"] == 84671, "Incorrect host coverage")
    previous = private_read(args.verified_canary) if args.verified_canary else None
    roster = data["fields"]
    rows, by_index = [], {}
    for r in roster["occurrences"]:
        if doi not in r["direct_doi_keys"] or (previous is None and r["ordinal"] != pilot):
            continue
        records = roster["records_by_bacdive_id"][str(r["bacdive_id"])]
        require(len(records) == 1, "Ambiguous BacDive record")
        record, = records
        bindings = bound_fields(record, r, doi)
        if not bindings:
            continue
        excluded = {"current_authored": r["occurrence_id"] in authored, "historical": r["occurrence_id"] in historic,
                    "frozen": r["occurrence_id"] in frozen, "reserved_ordinal": r["ordinal"] in selection["excluded_ordinals"],
                    "reserved_strain": r["bacdive_id"] in selection["excluded_bacdive_ids"]}
        case = {"original": r, "raw_index": record["raw_index"], "unique_field_reference_dois": bindings,
                "all_record_doi_mentions": record["record_doi_mentions"], "overlap": excluded}
        rows.append(case)
        by_index.setdefault(record["raw_index"], []).append(case)
    for index, raw in iter_records(args.raw):
        for case in by_index.pop(index, []):
            require(raw["General"]["BacDive-ID"] == case["original"]["bacdive_id"], "Wrong raw strain")
            check_source(raw, index, case, doi)
            case["names"] = [{"pointer": ptr, "species": item.get("species"), "strain_designation": item.get("strain designation")}
                             for ptr, item in nested_entries(raw, "Name and taxonomic classification", f"/{index}")]
            case["collection_entries"] = [{"pointer": ptr, "value": value}
                                          for ptr, value, _ in raw_accessions(raw, index)]
    require(not by_index, "Missing raw source")
    common = {"doi": doi, "input_sha256": {**PINS, "raw": RAW_SHA, "selection": sha(selection_bytes)},
              "cutoff_sizes": {"current_authored": 143, "historical": 488, "frozen": 10},
              "reservation_scope": selection["reservation_scope"],
              "m5": {"observed": host["finished"], "selected_keys": host["selected_roster_keys"],
                     "objects": [obj for obj in host["objects"] if doi in obj["matching_dois"]]},
              "new_assessments": 0, "new_credits": 0}
    one = [r for r in rows if r["original"]["ordinal"] == pilot]
    require(len(one) == 1, "Canary does not bind one original")
    canary = canonical({**common, "phase": "canary", "rows": one})
    output = canary
    if previous is not None:
        require(previous == canary, "Canary no longer matches")
        output = canonical({**common, "phase": "complete", "canary_sha256": sha(canary), "rows": rows,
                            "total": len(rows), "outside_checked_sets": sum(not any(r["overlap"].values()) for r in rows)})
    save_once(args.out, output)
    require(private_read(args.out) == output, "Private output changed")
    print(sha(output), len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in (*PINS, "selection", "raw", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--verified-canary", type=Path)
    run(parser.parse_args())
