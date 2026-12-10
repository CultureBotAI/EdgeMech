"""Compare two unresolved DSMZ reference literals with strain-local bibliography, 2026-12-10.

Read the pinned #800 report, official archival MED comparison and entire frozen
BacDive JSON. Save a private source and occurrence report for the named cases.
"""

import argparse
import gzip
import json
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from check_current_bacdive_reference_bibliography_20261210 import JOINED
from prepare_bacdive_citation_20261208 import objects
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

UNRESOLVED = "85ce69acb6851267eb6770dc9fdefd602982484cdc97428e83ba3ec2dc65e721"
MED = "edc84b4c8743f496e5e3997d6c2ffc487aa28161fbfaf3a67fdd20ddd87eef01"
SINGLE = "c26762323bb1e98874152569feb397fa61a0b5527c252efc749e9b10516d2b6a"
FIELD = {"gram": "gram stain", "shape": "cell shape", "motility": "motility"}
TARGETS = {
    "10.1099/ijs.0.00158-0": (14021, 14112, "G-1", "25360", "10.1099/ijs.0.000158-0", "19542109"),
    "10.1099/ijs.0.0299-0": (17748, 17964, "PAOHA-1", "26492", "10.1099/ijs.0.02909-0", "15143017"),
}


def compare(raw, source, literal, med_pairs, joined):
    idx, strain, designation, target_id, candidate, pmid = TARGETS[literal]
    taxon = raw["Name and taxonomic classification"]
    require(raw["General"]["BacDive-ID"] == strain and taxon["strain designation"] == designation,
            "Unexpected strain identity")
    require(source["identity_status"] == "NEITHER_EXACT_LOOKUP_RETURNED"
            and source["current_reference_ids"] == [target_id], "Unexpected current reference")
    fields = raw["Morphology"]["cell morphology"]
    require(isinstance(fields, dict), "Expected one morphology field owner")
    base = f"/{idx}"
    [(owner_pointer, owner)] = [
        (p, ref) for p, ref in objects(raw["Reference"], base + "/Reference")
        if ref["@id"] == fields["@ref"]
    ]
    require(str(owner["ID_cross_reference"]) == target_id
            and owner["doi/url"].lower() == "10.1128/msphere.00237-17", "Wrong compiler reference")
    bibliography = list(objects(raw["External links"]["literature"], base + "/External links/literature"))
    [(bibliography_pointer, entry)] = [(p, e) for p, e in bibliography if e.get("DOI", "").lower() == candidate]
    require(str(entry["Pubmed-ID"]) == pmid and (candidate, pmid) in med_pairs, "Unmatched article identity")
    originals = source["current_originals"]
    require(len(originals) == 3 and {r["family"] for r in originals} == set(FIELD)
            and len({r["occurrence_id"] for r in originals}) == 3, "Unexpected occurrence set")
    for row in originals:
        original = joined[row["ordinal"]]
        pointer = base + "/Morphology/cell morphology/" + FIELD[row["family"]]
        require(original["raw_record_index"] == idx and original["field_pointers"] == [pointer]
                and original["target_ids"] == [target_id] and original["unique_current_doi"] == literal
                and all(original[key] == row[key] for key in ("occurrence_id", "row_sha256", "family")),
                "Original field or reference identity differs")
    return {
        "strain": strain, "designation": designation, "species": taxon["species"],
        "current_dsmz_reference_number": target_id, "current_dsmz_doi_literal": literal,
        "compiler_reference_pointer": owner_pointer, "compiler_reference_id": fields["@ref"],
        "compiler_doi": owner["doi/url"], "strain_bibliography_pointer": bibliography_pointer,
        "strain_bibliography_doi": candidate, "strain_bibliography_pmid": pmid,
        "strain_bibliography_title": entry["title"], "alternative_role": "separate_strain_bibliography",
        "originals": [
            {"ordinal": r["ordinal"], "occurrence_id": r["occurrence_id"], "row_sha256": r["row_sha256"],
             "family": r["family"], "field_pointer": base + "/Morphology/cell morphology/" + FIELD[r["family"]],
             "raw_field_value": fields[FIELD[r["family"]]]}
            for r in originals
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--one", action="store_true")
    modes.add_argument("--verified-one", type=Path)
    args = parser.parse_args()
    verified = checked_file(args.verified_one, SINGLE) if args.verified_one else None
    source = json.loads(checked_file(
        args.root / "bacdive-current-reference-bibliography-20261210/full.json", UNRESOLVED
    ))["by_doi"]
    joined = json.loads(checked_file(
        args.root / "bacdive-current-reference-3527-20261210/joined-full.json", JOINED
    ))
    originals = {row["ordinal"]: row for row in joined["rows"]}
    med = json.loads(gzip.decompress(checked_file(
        args.root / "med-reported-access-20261210/full-local.json.gz", MED
    )))
    pairs = {(row["doi"], row["pmid"]) for row in med["pairs"]}
    misses = {key for key, result in source.items() if result["identity_status"] == "NEITHER_EXACT_LOOKUP_RETURNED"}
    require(misses == TARGETS.keys(), "Unexpected unresolved literals")
    first = next(iter(TARGETS))
    selected = [first] if args.one else list(TARGETS)
    indices = {TARGETS[key][0]: key for key in selected}
    cases = []
    for idx, raw in iter_records(args.raw):
        if idx in indices:
            key = indices[idx]
            case = compare(raw, source[key], key, pairs, originals)
            if verified and key == first:
                require(json.loads(verified)["cases"] == [case], "Saved canary differs on the same raw record")
            cases.append(case)
    require(len(cases) == len(selected), "Incomplete raw record set")
    report = {"raw_sha256": RAW_SHA, "source_sha256": UNRESOLVED, "med_sha256": MED,
              "cases": cases, "scientific_assessments_added": 0}
    if verified:
        report["canary_sha256"] = digest(verified)
    publish(args.out, encoded(report))
    print(digest(args.out.read_bytes()), len(cases))


if __name__ == "__main__":
    main()
