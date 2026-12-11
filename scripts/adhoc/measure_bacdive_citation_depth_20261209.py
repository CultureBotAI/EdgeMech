"""Count typed citation resources in frozen BacDive records and eligible explicit release links.

EdgeMech, 2026-12-09. Inputs are the #308 SQLite catalogue, #316 locator Parquet
and #315 scope. One occurrence or strain lookup and the full run use the same
classification. Output is private JSON. A DOI classification assigns no review credit.
"""

import argparse
import json
import os
import sqlite3
import stat
import zlib
from bisect import bisect_left
from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bridge_release_bacdive_locators_20261209 import SCHEMA
from identify_assembly_database_only_citations_20261209 import DOI as LPSN
from inventory_assembly_bacdive_citations_20261209 import STRAININFO_DATASET
from lookup_release_bacdive_citations_20261209 import SCOPE, checked
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from summarize_bacdive_locator_join_20261209 import CATALOG, MEMBER, PHASES, RAW, RELEASE

BRIDGE = PHASES["full"]["parquet"]
ROLES = ("bibliography_doi", "reference_doi")
CLASSES = {
    0: "no_typed_key",
    1: "lpsn_only",
    2: "straininfo_only",
    3: "lpsn_and_straininfo_only",
}
OTHER = "at_least_one_other_key"


def resource_mask(doi):
    if doi == LPSN:
        return 1
    if STRAININFO_DATASET.fullmatch(doi):
        return 2
    return 4


def label(mask):
    return CLASSES.get(mask, OTHER)


def records(db, selected=None):
    restriction, parameters = "", []
    if selected is not None:
        restriction = " WHERE r.bacdive_id IN (" + ",".join("?" for _ in selected) + ")"
        parameters = sorted(selected)
    rows = db.execute(
        "SELECT r.bacdive_id, r.record_index, d.role, d.normalized_doi FROM records r "
        "LEFT JOIN doi_occurrences d ON d.record_index=r.record_index AND d.role IN (?,?)"
        + restriction,
        (*ROLES, *parameters),
    )
    masks, indices, keys = {}, {}, defaultdict(lambda: defaultdict(set))
    for strain, index, role, key in rows:
        if indices.setdefault(strain, index) != index:
            raise ValueError("Ambiguous strain ID in frozen catalogue")
        masks[strain] = masks.get(strain, 0) | (resource_mask(key) if role else 0)
        if role and selected is not None:
            keys[strain][role].add(key)
    return masks, indices, keys


def scope_bits(directory):
    doc = json.loads(checked(directory / "selected-scope-manifest.json", SCOPE))
    ends, bitmaps = [], []
    for part in doc["partitions"]:
        bits = zlib.decompress(checked(directory / part["file"], part["sha256"]))
        rows = part["last"] - part["first"] + 1
        if (part["first"] != (ends[-1] + 1 if ends else 1)
                or len(bits) != (rows + 7) // 8 or digest(bits) != part["bitmap_sha256"]):
            raise ValueError("Invalid selected scope bitmap")
        ends.append(part["last"])
        bitmaps.append(bits)
    return doc, ends, bitmaps


def eligible(ordinal, ends, bitmaps):
    if not 1 <= ordinal <= ends[-1]:
        raise ValueError("Ordinal outside frozen release")
    i = bisect_left(ends, ordinal)
    offset = ordinal - (ends[i - 1] if i else 0) - 1
    return bool(bitmaps[i][offset // 8] & (1 << (offset % 8)))


def locator_rows(parquet, ordinal):
    columns = ["row_number", "bacdive_id"]
    group_ids = None
    if ordinal is not None:
        columns.append("occurrence_id")
        group_ids = []
        col = parquet.schema_arrow.get_field_index("row_number")
        for i in range(parquet.num_row_groups):
            meta = parquet.metadata.row_group(i).column(col).statistics
            if meta is None or not meta.has_min_max or meta.min <= ordinal <= meta.max:
                group_ids.append(i)
    for batch in parquet.iter_batches(columns=columns, row_groups=group_ids, batch_size=65536):
        columns_as_lists = [batch.column(i).to_pylist() for i in range(len(columns))]
        for row in zip(*columns_as_lists, strict=True):
            if ordinal is None or row[0] == ordinal:
                yield row


def classify_linked(ids, masks):
    mask = 0
    found = {strain for strain in ids if strain in masks}
    for strain in found:
        mask |= masks[strain]
    if not found:
        return "no_linked_raw_record", "all_missing"
    return label(mask), "complete" if len(found) == len(ids) else "partially_missing"


def detail(strain, masks, indices, keys):
    if strain not in masks:
        return {"bacdive_id": strain, "record_index": None, "class": "no_linked_raw_record"}
    return {
        "bacdive_id": strain, "record_index": indices[strain], "class": label(masks[strain]),
        "normalized_doi_keys_by_role": {
            role: sorted(keys[strain][role]) for role in ROLES
        },
    }


def run(args):
    scope, ends, bitmaps = scope_bits(args.scope)
    db = sqlite3.connect(":memory:")
    db.deserialize(checked(args.catalog, CATALOG))
    parquet = pq.ParquetFile(pa.BufferReader(checked(args.bridge, BRIDGE)))
    if parquet.schema_arrow != SCHEMA:
        raise ValueError("Unexpected frozen locator schema")
    single = args.ordinal is not None or args.bacdive_id is not None
    rows = locator_rows(parquet, args.ordinal)
    selected = None
    if args.bacdive_id is not None:
        selected = {args.bacdive_id}
        rows = ()
    if args.ordinal is not None:
        if not eligible(args.ordinal, ends, bitmaps):
            return {**authorities(), "ordinal": args.ordinal, "scope": "excluded_ontology_tuple"}
        rows = list(rows)
        selected = {row[1] for row in rows}
    masks, indices, keys = records(db, selected)
    db.close()
    if args.bacdive_id is not None:
        return {**authorities(), "record": detail(args.bacdive_id, masks, indices, keys)}
    categories, resolution = Counter(), Counter()
    found_ids, unknown_ids = set(), set()
    last = multi = locator_count = 0
    oid = None
    for ordinal, items in groupby(rows, key=itemgetter(0)):
        if ordinal <= last or not eligible(ordinal, ends, bitmaps):
            raise ValueError("Unordered or ineligible ordinal in frozen explicit locator bridge")
        last = ordinal
        ids = set()
        for item in items:
            ids.add(item[1])
            if single:
                if oid is not None and oid != item[2]:
                    raise ValueError("Multiple occurrence identities at one ordinal")
                oid = item[2]
            locator_count += 1
        cls, status = classify_linked(ids, masks)
        categories[cls] += 1
        resolution[status] += 1
        for strain in ids:
            (found_ids if strain in masks else unknown_ids).add(strain)
        multi += len(ids) > 1
    if single:
        return {
            **authorities(), "ordinal": args.ordinal, "scope": "eligible",
            "locator_occurrence_id": oid, "locator_count": locator_count,
            "class": next(iter(categories), "no_explicit_locator"),
            "resolution": next(iter(resolution), None),
            "linked_records": [detail(i, masks, indices, keys) for i in sorted(selected)],
        }
    if len(masks) != 99392 or found_ids != masks.keys() or locator_count != 8707014:
        raise ValueError("Full input census differs from frozen catalogue/bridge")
    return {
        **authorities(), "eligible_release_occurrences": scope["eligible"],
        "excluded_release_occurrences": scope["excluded"],
        "raw_records": len(masks), "raw_classes": dict(Counter(map(label, masks.values()))),
        "eligible_explicit_occurrences": sum(categories.values()),
        "eligible_without_explicit_locator": scope["eligible"] - sum(categories.values()),
        "eligible_explicit_classes": dict(categories), "explicit_resolution": dict(resolution),
        "eligible_with_multiple_distinct_strain_ids": multi,
        "raw_strain_ids_explicitly_reached": len(found_ids),
        "explicit_strain_ids_missing_from_raw": len(unknown_ids), "locator_tokens": locator_count,
    }


def authorities():
    return {
        "catalog_sha256": CATALOG, "raw_sha256": RAW, "locator_parquet_sha256": BRIDGE,
        "release_manifest_sha256": RELEASE, "edge_member_sha256": MEMBER,
        "scope_manifest_sha256": SCOPE, "typed_roles": list(ROLES),
        "lpsn_database_article": LPSN, "straininfo_fullmatch": STRAININFO_DATASET.pattern,
        "primary_paper_availability_assessed": False, "alternative_routes_assessed": False,
        "scientific_credit": 0, "calibration_credit": 0, "production_credit": 0,
    }


def save_private(path, data):
    save_once(path, data)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or f.read() != data:
            raise ValueError("Expected private matching saved result")
        if not os.path.samestat(info, path.lstat()):
            raise ValueError("Output identity changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "bridge", "scope", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--ordinal", type=int)
    selection.add_argument("--bacdive-id", type=int)
    selection.add_argument("--all", action="store_true")
    args = parser.parse_args()
    data = encoded(run(args))
    save_private(args.output, data)
    print(digest(data))


if __name__ == "__main__":
    main()
