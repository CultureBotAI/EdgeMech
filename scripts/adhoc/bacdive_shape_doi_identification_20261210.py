"""Join #345 cell-shape occurrences and #359 field DOI paths to #688, 2026-12-10.

Read three frozen private inputs offline and emit a private ordinal-level gzip
report. The census describes literal identifiers. Only a separately matched raw
reference item can receive an externally identified citation.
"""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_same_item_pmids_20261209 import publish
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from verify_bacdive_med_completeness_20261210 import checked_file, require

PINS = {
    "occurrences": "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514",
    "pairs": "8487325980a7ef76357b3b8e246d492b9b1eb80d3015a0021278b22c67a87da7",
    "census": "eaa85dc0e3b38793ea7da768d90a0089c6b571d3051cbf688b7f612eb2faf085",
}
LINKED = "shape_field_with_linked_bibliographic_doi"
NO_LINK = "shape_field_without_unique_literal_bibliographic_doi"
NO_FIELD = "no_exact_matching_shape_field"
COMPILATION = "10.1128/msphere.00237-17"


def classify(pair, entry):
    doi = pair["normalized_doi"]
    paths = pair["source_paths"]
    require(paths and all(p["role"] == "reference_doi" and p["normalized_doi"] == doi for p in paths),
            "Expected a typed DOI path for this literal")
    result = {"literal_doi": doi, "field_reference_paths": len(paths)}
    if entry is None:
        return {**result, "status": "literal_absent_from_census"}

    result["status"] = entry["identification"]
    if "pairs" in entry:
        result["literal_med_statuses"] = sorted({p["status"] for p in entry["pairs"]})
    if "registry_status" in entry:
        result["registry_status"] = entry["registry_status"]
    if "registry_type" in entry:
        result["registry_type"] = entry["registry_type"]
    if "external_citation_identity" in entry:
        alias = entry["external_citation_identity"]
        items = {(r["bacdive_id"], r["doi_pointer"]) for r in alias["raw_items"]}
        matched = [p for p in paths if (pair["bacdive_id"], p["pointer"]) in items
                   and p["entry_raw_reference_id"] == p["field_raw_reference_id"] == alias["raw_reference_id"]]
        result["alias_matched_paths"] = len(matched)
        if matched:
            result["external_indexed_doi"] = alias["indexed_doi"]
            result["alias_raw_pointers"] = sorted({p["pointer"] for p in matched})
        if len(matched) != len(paths):
            result["status"] = "alias_matches_some_paths" if matched else "alias_outside_raw_item"
    return result


def join(occurrences, pairs, literals):
    by_ordinal = {}
    for row in occurrences:
        number = row["row_number"]
        require(number not in by_ordinal, "Duplicate occurrence ordinal")
        by_ordinal[number] = row
    links = defaultdict(dict)
    for pair in pairs:
        number, doi = pair["row_number"], pair["normalized_doi"]
        row = by_ordinal.get(number)
        require(row is not None and all(row[k] == pair[k] for k in ("row_sha256", "occurrence_id", "bacdive_id")),
                "Pair does not identify the enrolled occurrence")
        require(doi not in links[number], "Duplicate occurrence–DOI pair")
        links[number][doi] = classify(pair, literals.get(doi))

    histogram, combinations, occurrences_by_status = Counter(), Counter(), Counter()
    pairs_by_status, keys_by_status = Counter(), defaultdict(set)
    all_keys = set()
    source_paths = alias_paths = compilation = compilation_with_other = 0
    rows = []
    for number, row in sorted(by_ordinal.items()):
        direct = links[number]
        disposition = row["disposition"]
        require(disposition in (LINKED, NO_LINK, NO_FIELD) and (disposition == LINKED) == bool(direct),
                "Disposition and direct DOI paths disagree")
        statuses = sorted({link["status"] for link in direct.values()}) or [disposition]
        combinations[" + ".join(statuses)] += 1
        occurrences_by_status.update(statuses)
        histogram[len(direct)] += 1
        for doi, link in direct.items():
            status = link["status"]
            pairs_by_status[status] += 1
            keys_by_status[status].add(doi)
            all_keys.add(doi)
            source_paths += link["field_reference_paths"]
            alias_paths += link.get("alias_matched_paths", 0)
        if COMPILATION in direct:
            compilation += 1
            compilation_with_other += len(direct) > 1
        rows.append({"row_number": number, "occurrence_id": row["occurrence_id"], "row_sha256": row["row_sha256"],
                     "disposition": disposition, "links": [direct[key] for key in sorted(direct)]})
    return {
        "summary": {
            "eligible_occurrences": len(rows), "occurrences_by_doi_count": histogram,
            "occurrences_by_status_combination": combinations, "occurrences_with_status": occurrences_by_status,
            "pairs_by_status": pairs_by_status, "distinct_keys_with_status": {s: len(k) for s, k in keys_by_status.items()},
            "distinct_occurrence_doi_pairs": sum(pairs_by_status.values()), "distinct_direct_dois": len(all_keys),
            "field_reference_paths": source_paths, "alias_matched_paths": alias_paths,
            "compilation_occurrences": compilation, "compilation_with_another_doi": compilation_with_other,
            "scientific_assessments_added": 0, "production_credit": 0, "calibration_credit": 0,
        }, "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINS, "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--ordinal", type=int, help="Select one real ordinal for a canary. Omit for the full cohort.")
    args = parser.parse_args()
    census = json.loads(gzip.decompress(checked_file(args.census, PINS["census"])))
    require(census["format"] == "edgemech-bacdive-doi-identification/v1" and census["phase"] == "full",
            "Expected full #688 literal-key report")

    def selected(name):
        for line in checked_file(getattr(args, name), PINS[name]).splitlines():
            row = json.loads(line)
            if args.ordinal is None or row["row_number"] == args.ordinal:
                yield row

    result = join(selected("occurrences"), selected("pairs"), census["literal_dois"])
    require(result["summary"]["eligible_occurrences"] == (15576 if args.ordinal is None else 1),
            "Wrong selected occurrence count")
    result.update(format="edgemech-shape-field-doi-identification/v1", ordinal=args.ordinal, sources=PINS)
    data = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode()
    publish(args.output, gzip_bytes(data))


if __name__ == "__main__":
    main()
