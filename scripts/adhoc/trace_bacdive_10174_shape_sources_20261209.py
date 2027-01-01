"""Trace the BacDive 10174 cell-shape reference to its original citation, December 9, 2026.

Inputs are the retained BacDive array, the frozen shape inventory from PR 345, and Figshare
file 6994457 on standard input. Output is one private, occurrence-specific citation trace.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

INVENTORY_SHA = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
ORDINAL = 3063547
DATASET = "10.6084/m9.figshare.4272392.v3"
COMPILATION = "10.1128/msphere.00237-17"


def compiled_record(stream):
    """Keep only the identity, morphology and bibliographic fields from the DLS-10 source row."""
    data = stream.read(1_955_557)
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != 1_955_556 or digest != "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26":
        raise ValueError("Figshare file differs from version 3 of article 4272392")
    fields = ("Genus name", "species name", "strain name", "culture collection codes", "cell shape", "article doi")
    matches = []
    with io.TextIOWrapper(io.BytesIO(data), encoding="latin-1", newline="") as text:
        for number, row in enumerate(csv.DictReader(text, delimiter="\t"), 1):
            if row["strain name"].strip().casefold() == "dls-10":
                matches.append({"data_row": number, "fields": {field: row[field] for field in fields}})
    if len(matches) != 1:
        raise ValueError(f"Expected one DLS-10 row in the pinned compilation, found {len(matches)}")
    return {"dataset_doi": DATASET, "file_id": 6994457, "file_sha256": digest, **matches[0]}


def trace(raw_path, inventory_path, source):
    data = inventory_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != INVENTORY_SHA:
        raise ValueError("Wrong cell-shape inventory")
    [edge] = [row for line in data.splitlines() if (row := json.loads(line))["row_number"] == ORDINAL]
    [index] = edge["raw_record_indices"]
    [record] = [row for i, row in iter_records(raw_path) if i == index]
    if record["General"]["BacDive-ID"] != edge["bacdive_id"] or edge["bacdive_id"] != 10174:
        raise ValueError("Raw record and release occurrence differ")
    [observation] = edge["matching_field_observations"]
    [link] = observation["reference_links"]
    [entry] = link["entries"]
    [citation] = entry["doi_occurrences"]
    raw_obs = record["Morphology"]["cell morphology"][0]
    position = int(entry["reference_pointer"].rsplit("/", 1)[1])
    owner = record["Reference"][position]
    if not (link["resolution"] == "unique" and raw_obs["@ref"] == link["raw_reference_id"] == owner["@id"]
            and raw_obs["cell shape"] == observation["raw_shape"] == "rod-shaped"
            and owner["doi/url"].lower() == citation["normalized_doi"] == COMPILATION):
        raise ValueError("The shape reference or compilation DOI changed")
    target_id = owner["ID_cross_reference"]
    targets = [f"/{index}/Reference/{i}" for i, ref in enumerate(record["Reference"]) if ref.get("@id") == target_id]
    fields = source["fields"]
    classification = record["Name and taxonomic classification"]
    raw_deposits = record["External links"]["culture collection no."].split(", ")
    source_deposits = [token.strip().replace("=", " ") for token in fields["culture collection codes"].split("|")]
    common = sorted(set(raw_deposits) & set(source_deposits))
    if not (classification["strain designation"] == fields["strain name"] == "DLS-10"
            and common == ["DSM 19367", "KCTC 19285"]
            and fields["Genus name"] == "Saxeibacter" and fields["species name"] == "lacteus"
            and fields["cell shape"] == "rod" and fields["article doi"] == "10.1099/ijs.0.65558-0"):
        raise ValueError(f"Uncorroborated source identity: {fields}")
    original = fields["article doi"].strip()
    [bibliography] = [
        {"pointer": f"/{index}/External links/literature/{i}/DOI", "doi": item["DOI"]}
        for i, item in enumerate(record["External links"]["literature"]) if str(item.get("DOI", "")).lower() == original.lower()
    ]
    return {
        "occurrence_id": edge["occurrence_id"], "ordinal": ORDINAL, "row_sha256": edge["row_sha256"],
        "retained_raw_sha256": RAW_SHA, "observation_inventory_sha256": INVENTORY_SHA,
        "generating_raw_version_certified": False,
        "object": edge["object"], "producer_rows": edge["producer_rows"], "bacdive_id": edge["bacdive_id"],
        "bacdive_species": classification["species"], "bacdive_designation": classification["strain designation"],
        "bacdive_deposits": raw_deposits, "shared_collection_accessions": common, "compilation_source_row": source,
        "field_pointer": observation["field_pointer"], "field_value": raw_obs["cell shape"],
        "field_ref_pointer": link["ref_pointer"], "reference_id": owner["@id"], "literal_compilation_doi": citation,
        "cross_reference_pointer": entry["reference_pointer"] + "/ID_cross_reference",
        "cross_reference_id": target_id, "matching_target_entries_within_raw_record": targets,
        "separate_raw_strain_bibliography": bibliography, "original_description_doi_from_dataset": original,
        "scope": "Single matched dataset row and source citation. Paper support requires inspecting the original article.",
        "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "inventory", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    result = encoded(trace(args.raw, args.inventory, compiled_record(sys.stdin.buffer)))
    save_once(args.output, result)
    if args.output.read_bytes() != result:
        raise ValueError("Saved source trace differs")
