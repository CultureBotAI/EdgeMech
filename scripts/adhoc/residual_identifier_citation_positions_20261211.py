"""Locate numbered DOI links in identifier metadata across the frozen BacDive residual.

2026-12-11. Extends the #978 source-position constraint using its physical scope.
Run one real --pilot, independently reopen the source and saved pilot, then pass
--verified-pilot and the independent pilot to count disjoint groups. The full
output contains aggregate counts and membership digests, without case profiles.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import CATALOG, CATALOG_READBACK, checked
from measure_bacdive_citation_depth_20261209 import save_private
from prepare_bacdive_citation_20261208 import digest, encoded
from residual_bacdive_record_citation_roles_20261211 import (
    CONTROL,
    PILOT,
    PINS,
    physical_rows,
    require,
    row_bytes,
)

PREVIOUS = "bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz"
PREVIOUS_SHA = "327e17158bf80fd9bcff4678abee506b819717b2d641019af4827f1b672988c7"
ATTRIBUTE_CONTROL = "bacdive-level-one-source-pilot-20261211/one-original-lookup.json"
ATTRIBUTE_CONTROL_SHA = "e5e0233c7a802852d50cd65abe1b69be6bec98c60a5d68dc8643a2a988584a15"
BRANCHES = ("Name and taxonomic classification/LPSN", "External links/straininfo link")


def branch(record_index, pointer):
    prefix = f"/{record_index}/"
    require(pointer.startswith(prefix), "Owner pointer falls outside the raw record")
    relative = pointer.removeprefix(prefix)
    for flag, name in zip((1, 2), BRANCHES, strict=True):
        if relative == name or relative.startswith(name + "/"):
            return flag
    return 4


def record_masks(db, control_key, only_control):
    condition = " WHERE r.bacdive_id=?" if only_control else ""
    parameters = (control_key,) if only_control else ()
    records = {}
    for identifier, index in db.execute(
        "SELECT bacdive_id,record_index FROM records r" + condition, parameters
    ):
        require(identifier not in records, "Duplicate native record")
        records[identifier] = [index, 0]
    pairs = []
    rows = db.execute(
        """SELECT DISTINCT r.bacdive_id,r.record_index,f.owner_pointer,f.ref_pointer,
                  f.reference_id,d.pointer,d.normalized_doi
           FROM records r JOIN field_reference_links f USING(record_index)
           JOIN doi_occurrences d ON d.record_index=f.record_index
               AND d.reference_id=f.reference_id AND d.role='reference_doi'"""
        + condition,
        parameters,
    )
    for identifier, index, owner, ref_pointer, ref_id, doi_pointer, doi in rows:
        records[identifier][1] |= branch(index, owner)
        if identifier == control_key:
            pairs.append((owner, ref_pointer, ref_id, doi_pointer, doi))
    return records, sorted(pairs)


def pilot_pairs(control):
    (strain,) = control["strains"]
    (record,) = strain["records"]
    return sorted(
        (
            link["owner_pointer"],
            link["ref_pointer"],
            link["reference_id"],
            mention["pointer"],
            mention["normalized_doi"],
        )
        for link in record["record_internal_field_reference_links"]
        for mention in record["doi_occurrences"]
        if mention["role"] == "reference_doi" and mention["reference_id"] == link["reference_id"]
    )


def predecessor_identity_digest(data, selected=None):
    hasher = hashlib.sha256()
    with gzip.open(io.BytesIO(data), "rt") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if selected is not None and int(row["row_number"]) not in selected:
                continue
            hasher.update(row_bytes((row["row_number"], row["occurrence_id"], row["row_sha256"])))
    return hasher.hexdigest()


def run(args):
    pilot = args.verified_pilot is None
    path, pin = (
        (ATTRIBUTE_CONTROL, ATTRIBUTE_CONTROL_SHA) if args.attribute else (CONTROL, PINS[CONTROL])
    )
    control = json.loads(checked(args.root / path, pin))
    pilot_number = 3059063 if args.attribute else PILOT
    prefix = "attribute-" if args.attribute else ""
    predicate = "biolink:has_attribute" if args.attribute else None
    (record_locator,) = (
        r for r in control["release_locators"] if r["release_field"] == "publications"
    )
    control_key = record_locator["bacdive_id"]
    exceptions = json.loads(checked(args.root / "doi-full-readback-v2.json", CATALOG_READBACK))
    malformed = {
        r["record_index"]
        for r in exceptions["malformed_doi_fields"]
        if r["role"] == "reference_doi"
    }
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(checked(args.root / "doi-full.sqlite", CATALOG))
        records, pairs = record_masks(db, control_key, only_control=pilot)
    require(pairs and pairs == pilot_pairs(control), "Pilot references differ from ordinary lookup")
    if not pilot:
        independent = json.loads(args.independent_pilot.read_bytes())
        if args.attribute:
            require(
                independent["pilot_tuples_sha256"] == digest(encoded(pairs)),
                "Raw pilot pointer digest differs",
            )
        else:
            require(
                independent["pilot_tuples"] == json.loads(encoded(pairs)),
                "Raw pilot pointers differ",
            )

    counts = Counter()
    source_sets = defaultdict(set)
    hashes = defaultdict(hashlib.sha256)
    physical_digest = hashlib.sha256()
    total = 0
    selected_ordinals = set() if args.attribute else None
    control_triple = (pilot_number, control["occurrence_id"], control["row_sha256"])
    pilot_result = None
    for identity, key in physical_rows(
        args.inventory, args.root, pilot_number if pilot else None, only_predicate=predicate
    ):
        index, mask = records.get(key, (None, -1))
        require(index not in malformed, "Malformed numbered DOI in the physical scope")
        counts[mask] += 1
        identity_bytes = row_bytes(identity)
        hashes[mask].update(identity_bytes)
        physical_digest.update(identity_bytes)
        if index is not None:
            source_sets[mask].add(index)
        total += 1
        if selected_ordinals is not None:
            selected_ordinals.add(identity[0])
        if identity[0] == pilot_number:
            require(
                identity == control_triple and key == control_key and mask == 3,
                "Source row or identifier link differs",
            )
            pilot_result = dict(
                identity=identity,
                mask=mask,
                pilot_pairs=pairs,
                catalog_sha256=CATALOG,
                ordinary_lookup_sha256=pin,
                physical_member_digest=digest(row_bytes(identity)),
            )
    require(pilot_result is not None, "Missing pilot")
    if pilot:
        require(total == 1, "Pilot cardinality differs")
        save_private(args.output / (prefix + "pilot.json"), encoded(pilot_result))
        return
    require(args.verified_pilot.read_bytes() == encoded(pilot_result), "Saved pilot differs")
    require(
        independent["identity"] == list(control_triple) and independent["mask"] == 3,
        "Independent pilot identity or scope differs",
    )
    predecessor = predecessor_identity_digest(
        checked(args.root / PREVIOUS, PREVIOUS_SHA), selected_ordinals
    )
    require(
        total == (32445 if args.attribute else 272818)
        and physical_digest.hexdigest() == predecessor,
        "Predecessor identity stream or population differs",
    )
    result = dict(
        prior_physical_scope=PREVIOUS_SHA,
        catalog_sha256=CATALOG,
        physical_originals=total,
        physical_identity_stream_sha256=predecessor,
        counts={str(k): counts[k] for k in range(-1, 8)},
        distinct_raw_records={str(k): len(source_sets[k]) for k in range(-1, 8)},
        membership_sha256={str(k): hashes[k].hexdigest() for k in range(-1, 8)},
        pilot_sha256=digest(encoded(pilot_result)),
        mapped_positions_added=0,
        scientific_assessments_added=0,
    )
    save_private(args.output / (prefix + "full.json"), encoded(result))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "inventory", "output"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    cli.add_argument("--independent-pilot", type=Path)
    cli.add_argument(
        "--attribute",
        action="store_true",
        help="Use the separately bounded attribute cohort and its own control.",
    )
    args = cli.parse_args()
    if (args.verified_pilot is None) != (args.independent_pilot is None):
        cli.error("full run requires --verified-pilot and --independent-pilot")
    os.umask(0o077)
    run(args)
