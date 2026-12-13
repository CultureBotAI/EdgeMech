"""Add signed BacDive production-field citations to the September field coverage.

Inputs are the sealed three-product audit, frozen catalogue supplement, earlier
per-DOI counts, and two dated census snapshots. Output is a private gzip TSV
with one row per roster key. EdgeMech citation coverage, 2026-12-13.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_oxygen_citation_paths import FIELD_MAP, PINS, verified_database

VIEWS = ("eligible", "mixed", "public_m5", "registered_m5")
COHORT_VIEWS = {"combined": "mixed", "public_origin": "public_m5", "registered": "registered_m5"}
CENSUS = {
    1103: "793e68bbf9bc543f488493971ab6ec5d63bef3e4e9e45e2a6d05fd10c9d96c9b",
    1104: "67419a3d4d67038af9f1132fce758a0f1401c499e39bfd8005d4c2073cdf087e",
}
ROSTERS = {
    "registered": "1631300c898fe087d3548d16c2b87a234beca4b91368ecb593c74d6ab2c0986f",
    "publisher-inclusive": "ad514563941619a8ced899dbd7bc4382f537b65e692feffb1c78fa05678a128b",
}
CATALOGUE = "catalogue-field-doi-positions-791-20261212/full-overlap.tsv"
CATALOGUE_SHA = "0b77220673bf786698c3c5e342741bc51d45ae9356fc1c444e3f85c95d22dce8"
AUDIT = "bacdive-three-product-citations-20261213/full.json"
AUDIT_SHA = "a1e1769ac84db79bb0b6271bb45b5f02b4c9f9c91b38217110395765dc985299"
ADDITION_1104 = (
    "combined",
    295304,
    "urn:kg-microbe:occurrence:v1:799b0c6a7bedadae328a8fb16287f5bed664bab34ab47e5458fc2c69bc65af6f",
    "aa03e78e6461c87f3e39f66befe73aba8ee0fd353c10673569c5b3f4af5aff0c",
    "METPO:2000222",
    "infores:metatraits",
    "m1_only_six_axis",
)


def checked_bytes(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    return data


def census_members(root, cutoff):
    path = root / f"non-subclass-predicate-coverage-{cutoff}-20261213/cohort.sqlite"
    with verified_database(path, CENSUS[cutoff]) as db:
        return set(db.execute("SELECT co,o,occ,h,pred,src,role FROM v WHERE scope='retained'"))


def qualified_catalogue_pairs(catalogue):
    return {
        (int(r["ordinal"]), r["occurrence_id"], r["row_sha256"], r["doi"])
        for r in catalogue
        if r["attribution"] == "unique_source_field"
    }


def verify_carry_forward(prior, current, catalogue_pairs, field_map):
    if prior - current or current - prior != {ADDITION_1104}:
        raise ValueError("Unexpected retained census membership change")
    # The exact addition is ordinary MetaTraits. The oxygen supplement is restricted
    # to BacDive has_phenotype; the seven-map and catalogue can contain other sources.
    ordinal = ADDITION_1104[1]
    if (
        any(pair[0] == ordinal for pair in catalogue_pairs)
        or field_map.execute(
            "SELECT 1 FROM lookup WHERE ordinal=? AND sole_or_all=1 LIMIT 1", (ordinal,)
        ).fetchone()
    ):
        raise ValueError(f"New member {ordinal} contributes earlier field coverage")


def additional_counts(rows, catalogue_pairs, members):
    """Count unique physical original/work pairs beyond the frozen field sources."""
    census = defaultdict(dict)
    for cohort, ordinal, occurrence, digest, predicate, source, _ in members:
        census[ordinal][COHORT_VIEWS[cohort]] = (occurrence, digest, predicate, source)
    counts = defaultdict(Counter)
    seen_ordinals = set()
    for row in rows:
        ordinal = row["ordinal"]
        if ordinal in seen_ordinals:
            raise ValueError(f"Duplicate original {ordinal}")
        seen_ordinals.add(ordinal)
        identity = (row["occurrence_id"], row["row_sha256"], row["predicate"], "infores:bacdive")
        if any(other != identity for other in census[ordinal].values()):
            raise ValueError(f"Conflicting census identity for {ordinal}")
        if row["predicate"] not in {"METPO:2000202", "METPO:2000222"}:
            raise ValueError(f"Unexpected product predicate for {ordinal}")
        # The earlier oxygen supplement uses biolink:has_phenotype exclusively.
        for doi in set(row["conservative_dois"]) - set(row["existing_strict_dois"]):
            if (ordinal, *identity[:2], doi) in catalogue_pairs:
                continue
            counts[doi]["eligible"] += 1
            for cohort in census[ordinal]:
                counts[doi][cohort] += 1
    return counts


def extend_roster(prior_rows, counts, only_doi=None):
    seen = set()
    selected = []
    for prior in prior_rows:
        doi = prior["doi"]
        if doi in seen:
            raise ValueError(f"Repeated roster key {doi}")
        seen.add(doi)
        if only_doi is not None and doi != only_doi:
            continue
        output = {"doi": doi}
        for view in VIEWS:
            prior_union = int(prior[f"union_{view}"])
            output[f"frozen_{view}"] = int(prior[f"frozen_{view}"])
            output[f"oxygen_agreement_{view}"] = int(prior[f"oxygen_agreement_{view}"])
            added = counts.get(doi, {}).get(view, 0)
            output[f"three_product_additional_{view}"] = added
            output[f"union_{view}"] = prior_union + added
        selected.append(output)
    if counts.keys() - seen:
        raise ValueError("Product DOI missing from the requested roster")
    if not selected:
        raise ValueError("No matching roster rows")
    return selected


def coverage(root, roster, only_doi):
    members = census_members(root, 1104)
    audit = json.loads(checked_bytes(root / AUDIT, AUDIT_SHA))
    catalogue = io.StringIO(checked_bytes(root / CATALOGUE, CATALOGUE_SHA).decode())
    pairs = qualified_catalogue_pairs(csv.DictReader(catalogue, delimiter="\t"))
    with verified_database(root / FIELD_MAP, PINS[FIELD_MAP]) as field_map:
        verify_carry_forward(census_members(root, 1103), members, pairs, field_map)
    counts = additional_counts(audit["rows"], pairs, members)
    prior = root / "bacdive-oxygen-agreement-coverage-1103-20261213" / f"{roster}.tsv.gz"
    table = io.StringIO(gzip.decompress(checked_bytes(prior, ROSTERS[roster])).decode())
    return extend_roster(csv.DictReader(table, delimiter="\t"), counts, only_doi)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--roster", required=True, choices=ROSTERS)
    parser.add_argument("--doi", help="Write one DOI row for the real-data pilot")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = coverage(args.evidence, args.roster, args.doi)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=result[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)
    compressed = gzip.compress(buffer.getvalue().encode(), mtime=0)
    with args.out.open("xb") as output:
        output.write(compressed)
