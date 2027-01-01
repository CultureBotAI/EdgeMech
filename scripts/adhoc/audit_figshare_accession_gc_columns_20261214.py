"""Audit the accession and GC columns of the retained IJSEM compilation for PR 1832.

Read the pinned Figshare deposit, frozen BacDive archive, indexed primary abstract,
LPSN record and worksheet. Write identifier evidence and physical citation roles as
JSON. By default check deposited row 1. --all also counts column formats throughout
the deposit. The audit leaves the original cells unchanged. December 14, 2026.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path

from compiled_article_citations_20261214 import COMPILER, rows, verified_sources
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

DATASET = "gram-opposition-field-references-20261210/IJSEM_pheno_db_v1.0.txt"
PAPER = "compiler-med-abstract-access-20261210/responses/2d9a21890bde0418a4702fcf2ec043b58e9187d08b2cfc192df78c9db26a56a9.json"
SHEET = "figshare-integrated-marine-and-soil-citations-1190-20261214/originals.tsv.gz"
PINS = {
    DATASET: "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    PAPER: "aaccfb9fc8e1e06bca8908c3d1ffdd8718d74187a99dd5f726c816383f77ccd5",
    SHEET: "e302278bf9634a67afaaa191a5ef05eaeacc256efec5f6804cb0b07a3af06d97",
}
AUTHORITY_PIN = "149e13f373cff56d87321f0a2a154e7c463db0070b66cd581f2a17e25b6689fb"
ACC = "16S rDNA accession number"
GC = "DNA GC content (mol%)"
DOI = "10.1099/ijs.0.65700-0"


def cell_format(value):
    """Classify whole strings. A positive format match alone proves no identity."""
    value = value.strip()
    if re.fullmatch(r"(?:[A-Z][0-9]{5}|[A-Z]{2}(?:[0-9]{6}|[0-9]{8}))(?:\.[0-9]+)?", value):
        return "accession_syntax"
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        if 0 <= float(value) <= 100:
            return "numeric_0_to_100"
        return "other_numeric"
    if value.upper() in {"", "NA", "N/A"}:
        return "empty_or_na"
    return "other_text"


def native_evidence(raw):
    owners = defaultdict(list)
    selected = {}
    total = 0
    for index, record in iter_records(raw):
        total += 1
        bid = record["General"]["BacDive-ID"]
        for base, section in nested_entries(record, "Sequence information", f"/{index}"):
            for ptr, item in nested_entries(section, "16S sequences", base):
                accession = item.get("accession")
                if accession in ("DQ987877", "AB576125"):
                    owners[accession].append({"bacdive_id": bid, "pointer": ptr + "/accession"})
        if bid == 5958:
            selected = {
                "raw_index": index,
                "bacdive_id": bid,
                "culture_numbers": [v for _, v, _ in raw_accessions(record, index)],
                "species": [
                    v.get("species")
                    for _, v in nested_entries(
                        record, "Name and taxonomic classification", f"/{index}"
                    )
                ],
                "morphology": [
                    {k: v.get(k) for k in ("@ref", "motility", "gram stain")}
                    for base, section in nested_entries(record, "Morphology", f"/{index}")
                    for _, v in nested_entries(section, "cell morphology", base)
                ],
                "compiler_reference": [
                    {"pointer": ptr, "id": item.get("@id")}
                    for ptr, item in nested_entries(record, "Reference", f"/{index}")
                    if str(item.get("doi/url", "")).strip().casefold() == COMPILER
                ],
            }
    return {"record_count": total, "observed_accession_owners": dict(owners), "case": selected}


def audit(root, raw, authority_path, all_rows):
    authority_bytes = authority_path.read_bytes()
    if hashlib.sha256(authority_bytes).hexdigest() != AUTHORITY_PIN:
        raise ValueError("Unexpected LPSN type record")
    authority = json.loads(authority_bytes)
    with (root / DATASET).open(encoding="latin-1", newline="") as stream:
        table = csv.DictReader(stream, delimiter="\t")
        first = next(table)
        formats = Counter()
        candidates = []
        if all_rows:
            for number, row in enumerate(chain([first], table), 1):
                if None in row or None in row.values():
                    raise ValueError(f"Wrong number of columns on deposited row {number}")
                pair = cell_format(row[ACC]), cell_format(row[GC])
                formats[pair] += 1
                if pair == ("numeric_0_to_100", "accession_syntax"):
                    candidates.append(number)
    (primary,) = [
        item
        for item in json.loads((root / PAPER).read_bytes())["resultList"]["result"]
        if item["id"] == "18599720" and item["source"] == "MED"
    ]
    if (
        first[ACC] != "60.2"
        or first[GC] != "DQ987877"
        or first["strain name"] != "CGSA15"
        or first["Genus name"] + " " + first["species name"] != authority["full_name"]
        or not {"CGSA15", "CGMCC 1.6783", "CECT 7303"}.issubset(authority["type_strain_names"])
        or first["culture collection codes"] != "CGMCC=1.6783|CECT=7303"
        or str(authority["publication_pmid"]) != primary["id"]
        or primary["doi"] != authority["publication_doi"]
        or primary["doi"] != first["article doi"]
        or primary["doi"] != DOI
        or primary["pageInfo"].split("-")[0] != first["article first page"]
        or primary["pubYear"] != first["IJSEM year"]
        or "genomic DNA G+C content of strain CGSA15(T) was 60.2 mol%"
        not in primary["abstractText"]
    ):
        raise ValueError("Row 1 and the primary GC or bibliographic evidence disagree")
    native = native_evidence(raw)
    if (
        native["case"].get("species") != ["Halorubrum luteum"]
        or any(
            [item["bacdive_id"] for item in native["observed_accession_owners"].get(acc, [])]
            != [5958]
            for acc in ("DQ987877", "AB576125")
        )
        or native["case"]["compiler_reference"] != [{"pointer": "/5828/Reference/3", "id": 32566}]
        or [item["@ref"] for item in native["case"]["morphology"]] != [32566]
    ):
        raise ValueError("The native strain, accession owners or morphology references disagree")
    originals = []
    for row in rows(root / SHEET):
        if row["dataset_row"] != "1":
            continue
        if (row["bacdive_ids"], row["dataset_citation_work"], row["compiler_work"]) != (
            "5958",
            DOI,
            COMPILER,
        ):
            raise ValueError("The original links to a different record or paper")
        originals.append(
            {
                k: row[k]
                for k in (
                    "ordinal",
                    "occurrence_id",
                    "row_sha256",
                    "family",
                    "field_pointers",
                    "compiler_qualified",
                    "compiler_conditional",
                    "citation_native_lines",
                    "citation_field_qualified",
                )
            }
        )
    if {r["ordinal"] for r in originals} != {"6950237", "6950250"}:
        raise ValueError("Unexpected September multiplicity")
    result = {
        "data_row": 1,
        "cells_as_deposited": {
            key: first[key] for key in (ACC, GC, "article doi", "culture collection codes")
        },
        "primary": {k: primary[k] for k in ("id", "doi", "title", "pubYear", "pageInfo")},
        "primary_reported_gc_mol_percent": 60.2,
        "authority_molecule_identifiers": [r["identifier"] for r in authority["molecules"]],
        "native": native,
        "physical_originals": originals,
    }
    if all_rows:
        result["deposited_rows"] = sum(formats.values())
        result["column_format_counts"] = [
            {"accession_column": a, "gc_column": g, "rows": n}
            for (a, g), n in sorted(formats.items())
        ]
        result["numeric_accession_with_accession_shaped_gc_rows"] = candidates
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--lpsn", type=Path, required=True)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    with verified_sources(args.evidence, PINS) as snapshot:
        print(json.dumps(audit(snapshot, args.raw, args.lpsn, args.all), indent=2))
