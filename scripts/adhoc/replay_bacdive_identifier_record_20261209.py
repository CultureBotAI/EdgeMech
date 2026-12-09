"""Replay one frozen BacDive strain's DOI spans and taxonomic identity for EdgeMech #444.

Inputs: the raw JSON download and #308 DOI catalogue. Output: one private
bibliographic/identity projection. The arguments select a single strain, 2026-12-09.
"""

import argparse
import json
import sqlite3
from pathlib import Path

from check_microbedecoder_assembly_bacdive_20261209 import raw_pointer
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records

CATALOG_SHA256 = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"


def projection(raw_path, catalog_path, strain_id, index):
    catalog_bytes = catalog_path.read_bytes()
    if digest(catalog_bytes) != CATALOG_SHA256:
        raise ValueError("Unexpected DOI catalogue")
    db = sqlite3.connect(":memory:")
    db.deserialize(catalog_bytes)
    del catalog_bytes
    db.row_factory = sqlite3.Row
    candidates = db.execute("SELECT record_index FROM records WHERE bacdive_id=?", (strain_id,))
    if [row[0] for row in candidates] != [index]:
        raise ValueError("Missing, different or ambiguous raw record")
    selected = None
    for i, record in iter_records(raw_path):
        if i == index:
            selected = record
    if selected is None or selected["General"]["BacDive-ID"] != strain_id:
        raise ValueError("Wrong raw source identity")

    def get(pointer):
        return raw_pointer(selected, index, pointer)

    mentions = []
    for row in db.execute(
        "SELECT pointer,role,raw_token,normalized_doi,start_char,end_char,reference_pointer,"
        "reference_id FROM doi_occurrences WHERE record_index=? ORDER BY pointer,start_char",
        (index,),
    ):
        item = dict(row)
        field = get(item["pointer"])
        start, end = item["start_char"], item["end_char"]
        if not 0 <= start < end <= len(field) or field[start:end] != item["raw_token"]:
            raise ValueError("Literal DOI differs at the recorded pointer/span")
        if item["reference_pointer"]:
            ref = get(item["reference_pointer"])["@id"]
            if str(ref) != item["reference_id"]:
                raise ValueError("Original typed reference identity differs")
            item["raw_reference_id"] = ref
        mentions.append(item)
    # Only typed pointers on the taxonomic/identifier owners can be relevant to this check.
    links = []
    tax_pointer = f"/{index}/Name and taxonomic classification"
    for row in db.execute(
        "SELECT owner_pointer,ref_pointer,reference_id,raw_reference_id FROM field_reference_links "
        "WHERE record_index=? AND (owner_pointer=? OR owner_pointer LIKE ? OR owner_pointer=?) "
        "ORDER BY ref_pointer",
        (index, tax_pointer, tax_pointer + "/%", f"/{index}/External links"),
    ):
        item = dict(row)
        reference = json.loads(item["raw_reference_id"])
        literal = get(item["ref_pointer"])
        if type(reference) is not type(literal) or reference != literal:
            raise ValueError("Raw taxonomic owner reference differs")
        links.append(item)
    raw_sha = db.execute("SELECT value FROM metadata WHERE key='raw_sha256'").fetchone()[0]
    db.close()
    tax = selected["Name and taxonomic classification"]
    identity = {
        f"/{index}/General/BacDive-ID": strain_id,
        f"/{index}/External links/culture collection no.": selected["External links"].get(
            "culture collection no."
        ),
    }
    for name in ("species", "full scientific name", "strain designation"):
        if name in tax:
            identity[f"/{index}/Name and taxonomic classification/{name}"] = tax[name]
    return {
        "raw_sha256": raw_sha,
        "catalog_sha256": CATALOG_SHA256,
        "record_index": index,
        "raw_identity_pointers": identity,
        "doi_mentions": mentions,
        "taxonomic_and_external_container_reference_links": links,
        "paper_support_assessed": False,
        "scientific_credit": 0,
        "production_credit": 0,
        "calibration_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "catalog", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--bacdive-id", required=True, type=int)
    parser.add_argument("--record-index", required=True, type=int)
    args = parser.parse_args()
    data = encoded(projection(args.raw, args.catalog, args.bacdive_id, args.record_index))
    save_once(args.output, data)
    if (
        args.output.is_symlink()
        or args.output.stat().st_mode & 0o077
        or args.output.read_bytes() != data
    ):
        raise ValueError("Private raw readback changed")
    print(digest(data))


if __name__ == "__main__":
    main()
