"""EdgeMech, 2026-12-14. Audit the two native owners of the Maribacter row 1706 deposits.

Read the frozen BacDive archive, IJSEM compilation, LPSN authority and indexed
article. Emit bibliographic identifiers, accession owners and source locations.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import duckdb
from compiled_article_citations_20261214 import (
    COMPILER,
    PINS,
    PRIOR,
    identity,
    rows,
    verified_sources,
)
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

DATASET = "gram-opposition-field-references-20261210/IJSEM_pheno_db_v1.0.txt"
MED = "compiler-med-abstract-access-20261210/responses/c37bec9bf45a5c69366b716270bb9bb7e124f0839cdca99e6ef427977e57e092.json"
SMALL_PINS = {
    DATASET: "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
    MED: "9a9fefe48cf96ea4b1793f5804b016733eedf09603661c977438a926122616a4",
}
BANK_CODES = {"KCTC12966", "CCUG47098", "KMM3903", "DSM19840", "DSM16470", "CIP108493"}
TARGET_BANK_NUMBER = re.compile(r"\b(KCTC|CCUG|KMM|DSM|CIP)\s*=\s*(?=\d)")
ACCESSION = "AY271623"
AUTHORITY_SHA = "eb593b982c96de4126f81b3c33a4d32b3e5485387dbf91a017819ae82484c4bf"
LOOKUP = "release-citation-lookup-1189-20261214/full/citations.duckdb"
CONDITIONAL = "conditional-field-work-reading-1189-20261214/conditional-pairs.tsv.gz"
WORKSHEET = "figshare-integrated-strain-citations-1188-20261214/originals.tsv.gz"
PAIR_PINS = {
    CONDITIONAL: "df3124e95ad3594dee4b1d5c471f00ca19aa7c78a38bc75926003d42222d2c7f",
    PRIOR: PINS[PRIOR],
    LOOKUP: "70a92cbc3136889f4de6dbcbfcd4daf10eac6e90217591283c276236603de3df",
    WORKSHEET: "e64d9784ac9c09970322ddfd835984996af520a74ada563c62d2c6ba38e91318",
}


def deposit_codes(text):
    """Extract the target culture identifiers from complete tokens."""
    # An equals sign can join a bank to its number or separate two identifiers.
    normalized = TARGET_BANK_NUMBER.sub(r"\1", text.upper())
    values = re.split(r"[,/|;=]", normalized)
    return {re.sub(r"\s+", "", value).removesuffix("T") for value in values} & BANK_CODES


def archive_owners(raw):
    owners = defaultdict(list)
    records = {}
    total = 0
    for index, record in iter_records(raw):
        total += 1
        bid = record["General"]["BacDive-ID"]
        native_codes = {}
        for ptr, value, _ in raw_accessions(record, index):
            for code in deposit_codes(value):
                native_codes[code] = ptr
        accessions = {}
        for path, source in nested_entries(record, "Sequence information", f"/{index}"):
            for ptr, entry in nested_entries(source, "16S sequences", path):
                accession = entry.get("accession")
                if isinstance(accession, str):
                    accessions[accession.strip()] = ptr + "/accession"
        evidence = dict(native_codes)
        if ACCESSION in accessions:
            evidence[ACCESSION] = accessions[ACCESSION]
        for token, pointer in evidence.items():
            owners[token].append([index, bid, pointer])
        if evidence:
            names = []
            for ptr, entry in nested_entries(
                record, "Name and taxonomic classification", f"/{index}"
            ):
                names.append(
                    {
                        "pointer": ptr,
                        "species": entry.get("species"),
                        "strain": entry.get("strain designation"),
                        "type": entry.get("type strain"),
                    }
                )
            records[bid] = {
                "raw_index": index,
                "names": names,
                "matched_codes": sorted(native_codes),
                "accessions": accessions,
            }
            if bid == 5604:
                records[bid]["morphology"] = record["Morphology"]["cell morphology"][0]
                records[bid]["field_references"] = [
                    [ptr, entry.get("@id"), entry.get("doi/url", "")]
                    for ptr, entry in nested_entries(record, "Reference", f"/{index}")
                ]
    return total, owners, records


def report(root, raw, lpsn_path):
    authority_bytes = lpsn_path.read_bytes()
    if hashlib.sha256(authority_bytes).hexdigest() != AUTHORITY_SHA:
        raise ValueError("LPSN content differs from the dated authority")
    authority = json.loads(authority_bytes)
    med = json.loads((root / MED).read_bytes())["resultList"]["result"][1]
    with (root / DATASET).open(encoding="latin-1", newline="") as stream:
        table = list(csv.DictReader(stream, delimiter="\t"))
    row = table[1705]
    selected = (
        "IJSEM year",
        "article doi",
        "article first page",
        "Genus name",
        "species name",
        "strain name",
        "culture collection codes",
        "16S rDNA accession number",
        "cell shape",
        "gram status",
        "motility",
    )
    table_owners = defaultdict(list)
    for n, entry in enumerate(table, 1):
        tokens = deposit_codes(entry["culture collection codes"]) | deposit_codes(
            entry["strain name"]
        )
        if entry["16S rDNA accession number"].strip() == ACCESSION:
            tokens.add(ACCESSION)
        for token in tokens:
            table_owners[token].append(n)
    total, owners, records = archive_owners(raw)
    return {
        "physical_pilot": 6928337,
        "dataset_row": 1706,
        "dataset_rows": len(table),
        "deposited": {k: row[k] for k in selected},
        "dataset_token_owners": table_owners,
        "archive_count": total,
        "native_token_owners": owners,
        "native_record_evidence": records,
        "authority": {
            k: authority[k]
            for k in (
                "id",
                "full_name",
                "type_strain_names",
                "molecules",
                "publication_doi",
                "publication_pmid",
                "ijsem_list_doi",
            )
        },
        "primary": {k: med[k] for k in ("id", "source", "doi", "title", "pubYear", "pageInfo")},
        "primary_type_clause_present": "KMM 3903T (=KCTC 12966T=CCUG 47098T)"
        in med["abstractText"],
    }


def confirm_identity(result):
    """Require the unique accession and the authority's explicit type for both native records."""
    authority = result["authority"]
    primary = result["primary"]
    dataset = result["deposited"]
    owners = result["native_token_owners"]
    records = result["native_record_evidence"]
    species = authority["full_name"]
    codes = {"KMM3903", "CCUG47098", "KCTC12966"}
    if (
        [r[:2] for r in owners[ACCESSION]] != [[5589, 5604]]
        or result["dataset_token_owners"][ACCESSION] != [1706]
        or not any(
            m["identifier"] == ACCESSION
            and m["database"] == "insdc-nucleotide"
            and m["kind"] == "16S rRNA gene"
            for m in authority["molecules"]
        )
        or any(result["dataset_token_owners"][code] != [1706] for code in codes)
        or any({r[1] for r in owners[code]} != {5604, 132751} for code in codes)
        or any(
            not any(n["species"] == species and n["type"] == "yes" for n in r["names"])
            for r in (records[5604], records[132751])
        )
        or not (codes | {"DSM19840", "DSM16470"})
        <= deposit_codes("|".join(authority["type_strain_names"]))
        or "DSM19840" not in records[5604]["matched_codes"]
        or "DSM16470" not in records[132751]["matched_codes"]
    ):
        raise ValueError("Accession or type identity is ambiguous")
    if (
        dataset["Genus name"] + " " + dataset["species name"] != species
        or deposit_codes(dataset["strain name"] + "|" + dataset["culture collection codes"])
        != codes
        or not result["primary_type_clause_present"]
        or species not in primary["title"]
        or primary["source"] != "MED"
        or str(authority["publication_pmid"]) != primary["id"]
        or dataset["article doi"] != primary["doi"]
        or authority["publication_doi"] != primary["doi"]
        or dataset["article first page"] != primary["pageInfo"].split("-")[0]
        or dataset["IJSEM year"] != primary["pubYear"]
    ):
        raise ValueError("The deposited species, article or publication coordinate did not match")


def physical_links(root, result, only=None):
    confirm_identity(result)
    native = result["native_record_evidence"][5604]
    item = native["morphology"]
    ref_ids = item["@ref"] if isinstance(item["@ref"], list) else [item["@ref"]]
    refs = [
        ptr
        for ptr, ref, value in native["field_references"]
        if ref in ref_ids and ref == 30026 and str(value).strip().lower() == COMPILER
    ]
    if refs != ["/5589/Reference/2"]:
        raise ValueError("Morphology item did not identify the compilation reference")
    article = result["primary"]["doi"]
    routes = {
        identity(row): row["source_routes"]
        for row in rows(root / PRIOR)
        if row["publication_work"] == article
    }
    selected = [row for row in rows(root / WORKSHEET) if row["bacdive_ids"] == "5604"]
    if {identity(row)[0] for row in selected} != {6928337, 6928392, 6928395}:
        raise ValueError("Unexpected set of original occurrences for record 5604")
    selected_keys = {identity(row) for row in selected}
    conditional_works = defaultdict(set)
    for row in rows(root / CONDITIONAL):
        if identity(row) in selected_keys:
            conditional_works[identity(row)].add(row["indexed_work"])
    cells = {
        "shape": ("cell shape", "cell shape", "rod-shaped", "rod"),
        "gram": ("gram stain", "gram status", "negative", "negative"),
        "motility": ("motility", "motility", "no", "non-motile"),
    }
    with duckdb.connect(str(root / LOOKUP), read_only=True) as db:
        positions = db.execute(
            """SELECT data_line,pointer FROM native_positions
            WHERE bacdive_id=5604 AND indexed_work=? ORDER BY data_line""",
            [article],
        ).fetchall()
        if len(positions) != 1:
            raise ValueError("Different species-paper bibliography binding")
        for old in selected:
            ordinal, occ, sha = identity(old)
            if only is not None and ordinal != only:
                continue
            field, column, native_value, deposited = cells[old["family"]]
            expected_pointer = "/5589/Morphology/cell morphology/0/" + field
            mapped = db.execute(
                """SELECT occurrence_id,row_sha256,indexed_work
                FROM field_citations WHERE ordinal=?""",
                [ordinal],
            ).fetchall()
            locators = db.execute(
                "SELECT occurrence_id,bacdive_id FROM record_locators WHERE ordinal=?", [ordinal]
            ).fetchall()
            field_works = {work for _, _, work in mapped}
            if (
                old["dataset_row"]
                or old["field_pointers"] != expected_pointer
                or any(row[:2] != (occ, sha) for row in mapped)
                or (COMPILER in field_works) != bool(int(old["compiler_qualified"]))
                or (COMPILER in conditional_works[identity(old)])
                != bool(int(old["compiler_conditional"]))
                or article in conditional_works[identity(old)]
                or article in field_works
                or locators != [(occ, 5604)]
                or item[field] != native_value
                or result["deposited"][column] != deposited
            ):
                raise ValueError(f"Source field or original identity disagreement at {ordinal}")
            yield dict(
                ordinal=ordinal,
                occurrence_id=occ,
                row_sha256=sha,
                bacdive_id=5604,
                dataset_row=1706,
                family=old["family"],
                field_pointers=expected_pointer,
                native_field_values=native_value,
                deposited_field_cell=deposited,
                additional_field_comparison="agrees",
                compiler_reference_items=refs[0],
                compiler_work=COMPILER,
                compiler_qualified=old["compiler_qualified"],
                compiler_conditional=old["compiler_conditional"],
                dataset_16s_accession=ACCESSION,
                corroborated_deposits="CCUG47098|KCTC12966",
                deposited_article_cell=result["deposited"]["article doi"],
                dataset_citation_work=article,
                independently_identified_article_work=article,
                citation_native_lines=positions[0][0],
                native_article_pointers=positions[0][1],
                citation_prior_compiler_routes=routes[(ordinal, occ, sha)],
                citation_field_qualified=int(article in field_works),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--lpsn", required=True, type=Path)
    parser.add_argument(
        "--links", action="store_true", help="emit the physical original-to-paper TSV"
    )
    parser.add_argument("--ordinal", type=int, choices=(6928337, 6928392, 6928395))
    args = parser.parse_args()
    if args.ordinal is not None and not args.links:
        parser.error("--ordinal requires --links")
    pins = {**SMALL_PINS, **PAIR_PINS} if args.links else SMALL_PINS
    with verified_sources(args.evidence, pins) as snapshot:
        result = report(snapshot, args.raw, args.lpsn)
        if args.links:
            links = list(physical_links(snapshot, result, args.ordinal))
            writer = csv.DictWriter(
                sys.stdout, fieldnames=list(links[0]), delimiter="\t", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(links)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
