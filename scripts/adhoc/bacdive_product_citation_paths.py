"""Audit numbered citations on signed BacDive metabolite-production fields.

Inputs: frozen September release, supplier, eligibility shards, BacDive archive,
DOI catalogue and seven-map. Output: private per-occurrence JSON. EdgeMech, 2026-12-13.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_oxygen_citation_paths import (
    CATALOG,
    FIELD_MAP,
    PINS,
    PRODUCER,
    RELEASE,
    SCOPE,
    resolve_position_references,
    selected_ordinals,
    verified_database,
    verified_edge_rows,
)
from kg_microbe_curation.identity import occurrence_id
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

SIGNS = {"METPO:2000202": "yes", "METPO:2000222": "no"}
PRODUCTS = {"CHEBI:24996": "lactate", "CHEBI:30089": "acetate", "CHEBI:16236": "ethanol"}
PILOT_ORDINAL = 3243537
MANIFEST_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
STRUCTURED_SCOPE = (
    "signed release predicates; exact structured production positions only; "
    "General keyword routes not evaluated; additional_dois relative to seven-map"
)


def product_rows(path, expected, *, all_products=False):
    def match(fields):
        return (
            fields["primary_knowledge_source"] == "infores:bacdive"
            and fields["predicate"] in SIGNS
            and (all_products or fields["object"] in PRODUCTS)
        )

    return verified_edge_rows(path, expected, lambda raw: b"METPO:20002" in raw, match)


def matched_positions(record, index, product, sign):
    for section_path, section in nested_entries(record, "Physiology and metabolism", f"/{index}"):
        for ptr, entry in nested_entries(section, "metabolite production", section_path):
            if f"CHEBI:{entry.get('Chebi-ID')}" == product and entry.get("production") == sign:
                yield ptr, entry


def work_sets(records):
    """Intersect alternative numbered entries, union co-citations, intersect matching fields."""
    candidates = set()
    fields = []
    for record in records:
        if not record["positions"]:
            fields.append(set())
        for pos in record["positions"]:
            field = set()
            for ref in pos["references"]:
                alternatives = [set(item["typed_dois"]) for item in ref["numbered_items"]]
                if alternatives:
                    candidates.update(set.union(*alternatives))
                    field.update(set.intersection(*alternatives))
            fields.append(field)
    return sorted(candidates), sorted(set.intersection(*fields) if fields else set())


def earlier_rows(db, ordinal, occurrence, digest):
    rows = []
    for occ, sha, doi, family, qualification, flag in db.execute(
        "SELECT occurrence_id,row_sha256,doi,family,qualification,sole_or_all "
        "FROM lookup WHERE ordinal=? ORDER BY doi,family,qualification",
        (ordinal,),
    ):
        if (occ, sha) != (occurrence, digest):
            raise ValueError(f"Field map has a different physical identity for {ordinal}")
        rows.append(
            {"doi": doi, "family": family, "qualification": qualification, "sole_or_all": flag}
        )
    return rows


def observations(archive, catalog, requests, *, include_native_item=True):
    native = defaultdict(list)
    for index, record in iter_records(archive):
        subject = f"kgmicrobe.strain:bacdive_{record['General']['BacDive-ID']}"
        for product, sign in sorted(requests.get(subject, ())):
            matched = list(matched_positions(record, index, product, sign))
            routes = [("metabolite production", ptr, item.get("@ref")) for ptr, item in matched]
            positions = resolve_position_references(catalog, record, index, routes)
            if include_native_item:
                for pos, (_, item) in zip(positions, matched, strict=True):
                    pos["native_item"] = item
            native[subject, product, sign].append({"index": index, "positions": positions})
    return native


def summarize(rows, *, all_products=False):
    work_sets_by_kind = {}
    for key in (
        "candidate_dois",
        "conservative_dois",
        "existing_strict_dois",
        "overlapping_strict_dois",
        "additional_dois",
    ):
        work_sets_by_kind[key] = {
            "originals": sum(bool(row[key]) for row in rows),
            "pairs": sum(len(row[key]) for row in rows),
            "works": len({doi for row in rows for doi in row[key]}),
        }
    if all_products:
        signs = Counter(r["predicate"] for r in rows)
        groups = {"by_signed_predicate": {predicate: signs[predicate] for predicate in SIGNS}}
    else:
        group_counts = Counter((r["product"], r["sign"]) for r in rows)
        groups = {
            "by_product_and_sign": [
                {"product": product, "sign": sign, "originals": group_counts[product, sign]}
                for product in PRODUCTS.values()
                for sign in SIGNS.values()
            ]
        }
    return {
        **groups,
        "field_matches": sum(bool(r["matching_fields"]) for r in rows),
        "matching_fields": sum(r["matching_fields"] for r in rows),
        "work_counts": work_sets_by_kind,
    }


def audit(kg, evidence, pilot, *, all_products=False, pilot_ordinal=None):
    if pilot_ordinal is not None and pilot_ordinal < 1:
        raise ValueError("The physical data ordinal must be positive")
    if pilot and pilot_ordinal is None:
        pilot_ordinal = PILOT_ORDINAL
    manifest = kg / Path(RELEASE).with_name("manifest.json")
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
        raise ValueError("Release manifest differs")
    _, physical = product_rows(kg / RELEASE, PINS[RELEASE], all_products=all_products)
    if pilot_ordinal is not None:
        physical = [row for row in physical if row[0] - 1 == pilot_ordinal]
        if len(physical) != 1:
            raise ValueError(f"Missing pilot ordinal {pilot_ordinal}")
    columns, supplied = product_rows(kg / PRODUCER, PINS[PRODUCER], all_products=all_products)
    suppliers = defaultdict(list)
    for line, digest, cells in supplied:
        suppliers[tuple(cells[c] for c in columns)].append({"line": line, "row_sha256": digest})
    selected = selected_ordinals(
        evidence / SCOPE, (line - 1 for line, _, _ in physical), PINS[SCOPE]
    )
    if pilot_ordinal is not None and pilot_ordinal not in selected:
        raise ValueError("Pilot is outside the frozen scope")
    requests = defaultdict(set)
    for line, _, fields in physical:
        if line - 1 in selected:
            requests[fields["subject"]].add((fields["object"], SIGNS[fields["predicate"]]))
    with verified_database(evidence / CATALOG, PINS[CATALOG]) as db:
        native = observations(
            kg / "data/raw/bacdive_strains.json", db, requests, include_native_item=not all_products
        )

    rows = []
    with verified_database(evidence / FIELD_MAP, PINS[FIELD_MAP]) as db:
        for line, digest, cells in physical:
            ordinal = line - 1
            if ordinal not in selected:
                continue
            producer = suppliers.get(tuple(cells[c] for c in columns))
            if not producer:
                raise ValueError(f"Missing exact supplier preimage for {ordinal}")
            occurrence = occurrence_id(
                manifest_sha256=MANIFEST_SHA,
                member=Path(RELEASE).name,
                member_sha256=PINS[RELEASE],
                row_number=ordinal,
                row_sha256=digest,
            )
            sign = SIGNS[cells["predicate"]]
            records = native[cells["subject"], cells["object"], sign]
            candidates, common = work_sets(records)
            previous = earlier_rows(db, ordinal, occurrence, digest)
            strict = {r["doi"] for r in previous if r["sole_or_all"]}
            edge_fields = {"predicate": cells["predicate"]}
            if not all_products:
                edge_fields = {
                    "subject": cells["subject"],
                    "predicate": cells["predicate"],
                    "object": cells["object"],
                    "relation": cells["relation"],
                    "release_publications": cells["publications"],
                    "product": PRODUCTS[cells["object"]],
                    "sign": sign,
                }
            rows.append(
                {
                    "ordinal": ordinal,
                    "release_line": line,
                    "row_sha256": digest,
                    "occurrence_id": occurrence,
                    **edge_fields,
                    "producer_rows": producer,
                    "raw_records": records,
                    "matching_fields": sum(len(r["positions"]) for r in records),
                    "candidate_dois": candidates,
                    "conservative_dois": common,
                    "existing_field_map": previous,
                    "existing_strict_dois": sorted(strict),
                    "overlapping_strict_dois": sorted(strict.intersection(common)),
                    "additional_dois": sorted(set(common) - strict),
                }
            )
    return {
        "input_sha256": {**PINS, "release_manifest": MANIFEST_SHA, "raw_records": RAW_SHA},
        "physical": len(physical),
        "eligible": len(rows),
        **summarize(rows, all_products=all_products),
        **({"scope": STRUCTURED_SCOPE} if all_products else {}),
        "rows": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--pilot-ordinal", type=int, help="Select a single eligible data ordinal")
    parser.add_argument(
        "--all-products", action="store_true",
        help="Compare all released objects for the two signed BacDive predicates",
    )
    args = parser.parse_args(argv)
    result = audit(
        args.kg, args.evidence, args.pilot, all_products=args.all_products,
        pilot_ordinal=args.pilot_ordinal,
    )
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, separators=(",", ":"))
        output.write("\n")


if __name__ == "__main__":
    main()
