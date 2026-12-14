"""Trace numbered sources of September BacDive descriptive temperature classes.

Inputs: authenticated merged release, BacDive supplier and archive, selected
scope, METPO mapping, historical routing table and numbered DOI index.
Output: private physical source report for one control or all four classes.
The comparison extracts bibliographic roles only. EdgeMech, 2026-12-14.
"""

import argparse
import json
from collections import Counter, defaultdict
from os.path import commonprefix
from pathlib import Path

from bacdive_oxygen_citation_paths import (
    CATALOG,
    MANIFEST_SHA,
    PINS,
    PRODUCER,
    RELEASE,
    SCOPE,
    resolve_position_references,
    selected_ordinals,
    verified_database,
    verified_edge_rows,
)
from bacdive_product_citation_coverage_20261213 import checked_bytes
from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from kg_microbe_curation.identity import occurrence_id
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

TERMS = {"METPO:1000614": "psychrophilic", "METPO:1000615": "mesophilic",
         "METPO:1000616": "thermophilic", "METPO:1000617": "hyperthermophilic"}
PILOT = 5954681
PILOT_SUBJECT = "kgmicrobe.strain:bacdive_166208"
SHEET = "data/raw/metpo_sheet.tsv"
SHEET_SHA = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
ROUTING = "li-166208-five-field-citation-controls-1109-20261213/archived-phenotype-routing.tsv"
ROUTING_SHA = "5bdca4c7c3fb3022ab69bea2ad003c2ce05cfc2bba72d7b7e0067dc5ca331442"


def tag_positions(record, index, label):
    for parent, section in nested_entries(record, "General", f"/{index}"):
        tags = section.get("keywords")
        if isinstance(tags, list):
            for i, tag in enumerate(tags):
                # The shared phenotype reader strips the literal. The independent
                # General writer normalizes list elements. These four keys are bare words.
                if isinstance(tag, str) and (tag.strip() == label or tag.lower() == label):
                    yield "keyword", f"{parent}/keywords/{i}", section.get("@ref")
        elif isinstance(tags, str) and tags.strip() == label:
            # Only the shared phenotype path consumes the entire scalar keyword.
            yield "keyword", f"{parent}/keywords", section.get("@ref")


def selected_edges(path, sha, terms, pilot_subject, pilot_endpoint):
    common_prefix = commonprefix(list(terms)).encode()
    return verified_edge_rows(
        path, sha, lambda line: common_prefix in line,
        lambda row: (row["primary_knowledge_source"] == "infores:bacdive"
                     and row["predicate"] == "biolink:has_phenotype" and row["object"] in terms
                     and (not pilot_subject or (row["subject"] == pilot_subject and row["object"] == pilot_endpoint))),
    )


def audit(kg, evidence, pilot, *, terms=TERMS, positions_for=tag_positions,
          pilot_ordinal=PILOT, pilot_subject=PILOT_SUBJECT, pilot_endpoint="METPO:1000616"):
    checked_bytes((kg / RELEASE).with_name("manifest.json"), MANIFEST_SHA)
    checked_bytes(kg / SHEET, SHEET_SHA)
    checked_bytes(evidence / ROUTING, ROUTING_SHA)
    filters = (terms, pilot_subject if pilot else None, pilot_endpoint)
    _, release = selected_edges(kg / RELEASE, PINS[RELEASE], *filters)
    if pilot and [n - 1 for n, _, _ in release] != [pilot_ordinal]:
        raise ValueError("Missing unique physical pilot")
    columns, supplied = selected_edges(kg / PRODUCER, PINS[PRODUCER], *filters)
    suppliers = defaultdict(list)
    for line, sha, row in supplied:
        suppliers[tuple(row[c] for c in columns)].append((line, sha))
    selected = selected_ordinals(evidence / SCOPE, (n - 1 for n, _, _ in release), PINS[SCOPE])
    if pilot and pilot_ordinal not in selected:
        raise ValueError("Pilot outside selected eligibility")
    subjects = defaultdict(set)
    for line, _, row in release:
        if line - 1 in selected:
            subjects[row["subject"]].add(row["object"])
    native = defaultdict(list)
    with verified_database(evidence / CATALOG, PINS[CATALOG]) as db:
        for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
            subject = f"kgmicrobe.strain:bacdive_{record['General']['BacDive-ID']}"
            for endpoint in subjects.get(subject, ()):
                positions = resolve_position_references(db, record, index, positions_for(record, index, terms[endpoint]))
                native[subject, endpoint].append({"index": index, "positions": positions})
    rows = []
    for line, sha, fields in release:
        ordinal = line - 1
        if ordinal not in selected:
            continue
        endpoint = fields["object"]
        producer = suppliers[tuple(fields[c] for c in columns)]
        records = native[fields["subject"], endpoint]
        if len(producer) != 1 or len(records) != 1:
            raise ValueError(f"Expected one matching supplier row and one native record for {ordinal}")
        positions = records[0]["positions"]
        keys = sorted({doi for p in positions for r in p["references"] for item in r["numbered_items"]
                       for doi in item["typed_dois"]})
        occurrence = occurrence_id(manifest_sha256=MANIFEST_SHA, member=Path(RELEASE).name,
                                   member_sha256=PINS[RELEASE], row_number=ordinal, row_sha256=sha)
        rows.append({"ordinal": ordinal, "occurrence_id": occurrence, "row_sha256": sha, "release_line": line,
                     "producer_line": producer[0][0], "producer_sha256": producer[0][1], "endpoint": endpoint,
                     "raw_records": records, "route": "+".join(sorted({p["route"] for p in positions})) or "no literal match",
                     "candidate_dois": keys})
    return {"physical": len(release), "eligible": len(rows), "eligible_route_counts": Counter(r["route"] for r in rows),
            "terms": terms, "input_sha256": {SHEET: SHEET_SHA, ROUTING: ROUTING_SHA, RELEASE: PINS[RELEASE],
                PRODUCER: PINS[PRODUCER], SCOPE: PINS[SCOPE], CATALOG: PINS[CATALOG], "manifest": MANIFEST_SHA,
                "raw_records": RAW_SHA}, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with staged_output(args.out) as staged:
        result = audit(args.kg, args.evidence, args.pilot)
        with staged.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, separators=(",", ":"))
            stream.write("\n")
