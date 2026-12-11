"""Trace administrative field parents for the #881 residual and registered comparison, 2026-12-11.

Read pinned local citation indices only. Store role counts and work identities without
organism names or observed values. One verified control per population precedes expansion.
"""

import argparse
import gzip
import json
import sqlite3
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import CATALOG, encode, load_catalogue, protected
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import read
from partition_eleven_family_literal_dois_20261211 import TYPES
from verify_bacdive_med_completeness_20261210 import digest, require

PARTITION = ("bacdive-eleven-roster-partition-20261211/full.json.gz",
             "256a088f83910011ea773add72f55f4a255e4e88a8d924fc49429910e6d1d7f1")
SELECTED = ("bacdive-eleven-roster-partition-20261211/unmapped-nondataset-raw-fields.txt",
            "afab4be3d760f1da57b243f09ff1b67a0aa0d8d6de7de406b1371535522d2686")
IDENTITY = ("bacdive-citation-source-index-20261210/all-final.json.gz",
            "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8")
REGISTERED = ("datacite-straininfo-registrations-20261210/full-replayed.json.gz",
              "82a9e027466b6ca26210771a933ba78c39d8907622cb401ffaf2f7c7cb2fe447")
GROUPS = {
    ("Name and taxonomic classification",): "name_and_classification_parent",
    ("Name and taxonomic classification", "LPSN"): "nomenclature_database",
    ("General",): "general_record_parent",
    ("General", "strain history"): "strain_history",
    ("External links",): "external_links_parent",
    ("External links", "straininfo link"): "straininfo_link",
    ("Sequence information", "16S sequences"): "sequence_database_record",
    ("Sequence information", "Genome sequences"): "sequence_database_record",
}
EXPLICIT_FIELDS = {
    "publication": "publication_identifier", "publications": "publication_identifier",
    "publication doi": "publication_identifier", "pubmed id": "publication_identifier",
    "culture collection no.": "collection_accession", "culture collection number": "collection_accession",
    "ncbi tax id": "numeric_taxon_identifier", "ncbi taxon id": "numeric_taxon_identifier",
    "ncbi taxid": "numeric_taxon_identifier",
}


def group(pointer, index):
    """Coordinates identify list members. A section-level reference remains at that section."""
    parts = pointer.split("/")
    require(parts[:2] == ["", str(index)] and len(parts) >= 3, "Wrong record pointer")
    path = tuple(s for s in parts[2:] if not s.isdecimal())
    require(bool(path), "Missing source field name")
    return GROUPS.get(path, EXPLICIT_FIELDS.get(path[-1].casefold(), "other_source"))


def trace(db, key, expected, work):
    roles = Counter()
    owners = {}
    occurrences = db.execute(
        "SELECT record_index,role,reference_id,reference_pointer FROM doi_occurrences "
        "WHERE normalized_doi=? AND role IN ('reference_doi','bibliography_doi')", (key,))
    for index, role, ref_id, ref_pointer in occurrences:
        if role == "bibliography_doi":
            roles["bibliography"] += 1
            continue
        refs = list(db.execute("SELECT pointer FROM reference_entries WHERE record_index=? AND reference_id IS ?",
                               (index, ref_id)))
        require((ref_pointer,) in refs, "Missing literal reference item")
        fields = list(db.execute("SELECT owner_pointer,ref_pointer FROM field_reference_links "
                                 "WHERE record_index=? AND reference_id=?", (index, ref_id)))
        if not fields:
            roles["unlinked_reference"] += 1
            continue
        if len(refs) != 1:
            roles["ambiguous_field_link"] += 1
            continue
        roles["unique_field_link"] += 1
        for parent, field_ref in fields:
            owners[index, ref_pointer, parent, field_ref] = group(parent, index)
    require(roles == Counter(expected["raw_mentions"]), "Literal mention classes differ from the raw source inventory")
    require(expected["field_status"] == "unmapped", "Already present in an enrolled family")
    return dict(literal_key=key, resolved_work=work, raw_mentions=dict(roles),
                owner_link_counts=dict(sorted(Counter(owners.values()).items())),
                family_status=expected["field_status"], in_dated_text_gap=expected["in_dated_42_text_gap"])


def run(root, cohort, out, verified):
    previous = protected(verified) if verified else None
    registered = cohort == "registered"
    source = REGISTERED if registered else IDENTITY
    source_json = json.loads(gzip.decompress(read(root, source)))
    partition = json.loads(gzip.decompress(read(root, PARTITION)))
    table = {row["doi"]: row for row in partition["rows"]}
    if registered:
        inventory = source_json["registrations"]
        keys = sorted(inventory)
        require(set(keys) == {k for k, row in table.items() if row["straininfo_dataset"]},
                "Registered and enrolled dataset sets differ")
        control = json.loads(read(root, TYPES))["datacite_control_doi"]
    else:
        keys = read(root, SELECTED).decode().splitlines()
        require(keys == sorted(k for k, row in table.items() if row["partition"] == "unmapped_unique_field_link"),
                "Selected residual differs")
        inventory = source_json["rows"]
        control = keys[0]

    with sqlite3.connect(":memory:") as db:
        load_catalogue(root, db)

        def row(key):
            item = inventory[key]
            if registered:
                require(item["resource_type_general"] == "Dataset" and item["landing_id_matches"] is True,
                        "Registration or landing ID differs")
            return trace(db, key, table[key], key if registered else item["work_doi"])

        pilot = row(control)
        if registered:
            require(pilot["owner_link_counts"] == {"straininfo_link": 1}, "Registered control source differs")
        if previous is None:
            result = pilot
        else:
            require(previous == encode(pilot), "Saved control differs before expanding field links")
            rows = [row(key) for key in keys]
            require(pilot == rows[keys.index(control)], "Control missing from full source trace")
            key_counts = Counter(group_name for item in rows for group_name in item["owner_link_counts"])
            links = Counter()
            for item in rows:
                links.update(item["owner_link_counts"])
            sources = [PARTITION, source, TYPES if registered else SELECTED, ("doi-full.sqlite", CATALOG)]
            result = dict(cohort=cohort, inputs=dict(sources), keys=len(rows), keys_by_group=dict(key_counts),
                          unique_owner_links_by_group=dict(links), rows=rows, added_release_attributions=0,
                          scope="Record-local typed references. Owner counts deduplicate item and field pointers "
                                "within each literal key. Broad parent sections do not identify a release edge.")
    data = encode(result)
    publish(out, data)
    require(protected(out) == data, "Private readback differs")
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--cohort", choices=("residual", "registered"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    run(args.root, args.cohort, args.out, args.verified_pilot)
