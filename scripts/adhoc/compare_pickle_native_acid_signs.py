"""Trace all acid-test fields of Long and Gu's eleven BacDive records, 2026-12-13.

EdgeMech review coverage. Compare the pinned raw JSON and paper to the complete
September release and BacDive producer. Write one TSV row per native field;
report any matching directed endpoints, even when the predicates differ.
"""

import argparse
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

from compare_pickle_acid_tables import DOI, EDGE_MEMBER_SHA, native_records, paper_rows

PRODUCER_SHA = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
RECORDS = {
    166155: "112-3",
    166156: "218-6",
    166157: "218-10",
    166158: "244-4",
    166159: "137-3",
    166160: "151-2B",
    166161: "220-4",
    166162: "187-3",
    166163: "257-1",
    166164: "47-3",
    166165: "159-4",
}
# Published table text in Poppler 26.06.0 uses Latin characters for Greek glyphs.
TABLE_NAMES = {
    ("320061", "methyl alpha-D-glucopyranoside"): ("methyl a-D-glucopyranoside", "rendered_anomer"),
    ("74863", "methyl beta-D-xylopyranoside"): ("methyl b-D-xylopyranoside", "rendered_anomer"),
    ("15963", "ribitol"): ("D-Adonitol", "chemical_synonym"),
    ("16808", "2-dehydro-D-gluconate"): ("2-ketogluconate", "paper_configuration_unspecified"),
    ("58143", "5-dehydro-D-gluconate"): ("5-ketogluconate", "paper_configuration_unspecified"),
}
CHEMICAL_SHA = "8175a828d7b421f3eaf3f7d2c87d87965d5dc8c82e0b9f4fc3c44a4b0753234f"
COLUMNS = (
    "bacdive_id",
    "strain",
    "utilization_index",
    "chemical",
    "native_name",
    "native_sign",
    "reference_index",
    "reference_id",
    "doi",
    "table",
    "page",
    "column",
    "strains_in_column",
    "table_text_layer_name",
    "table_cell",
    "producer_hits",
    "release_hits",
    "table_name_evidence",
)


def check_names(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != CHEMICAL_SHA:
        raise ValueError("Chemical authority projection differs from the frozen source")
    with path.open(encoding="utf-8", newline="") as handle:
        names = {
            row[0]: {text.casefold() for text in [row[2], *row[6].split("|")]}
            for row in csv.reader(handle, delimiter="\t")
        }
    for (ident, native), (printed, route) in TABLE_NAMES.items():
        authority_label = native if route == "rendered_anomer" else printed
        if authority_label.casefold() not in names[f"CHEBI:{ident}"]:
            raise ValueError(f"Missing chemical authority label for {ident}")


def index_endpoints(path, expected_sha, ids, release):
    prefixes = tuple(f"kgmicrobe.strain:bacdive_{i}\t".encode() for i in ids)
    digest = hashlib.sha256()
    result = defaultdict(list)
    with path.open("rb") as handle:
        # Release ordinals exclude the header; producer coordinates are physical lines.
        for position, line in enumerate(handle, start=0 if release else 1):
            digest.update(line)
            if line.startswith(prefixes):
                subject, predicate, obj, _, primary = (
                    line.decode().rstrip("\r\n").split("\t", 5)[:5]
                )
                ident = int(subject.removeprefix("kgmicrobe.strain:bacdive_"))
                result[ident, obj].append(f"{position}|{predicate}|{primary}")
    if digest.hexdigest() != expected_sha:
        raise ValueError(f"Unexpected source digest for {path}")
    if {ident for ident, _ in result} != set(ids):
        raise ValueError(f"Missing subject controls in {path}")
    return result


def field_rows(ident, record, tables, producer, release):
    strain = record["Name and taxonomic classification"]["strain designation"]
    if strain != RECORDS[ident]:
        raise ValueError(f"Wrong strain for {ident}")
    page, column, size, cells = tables[strain]
    for index, item in enumerate(record["Physiology and metabolism"]["metabolite utilization"]):
        if item.get("kind of utilization tested") != "builds acid from":
            continue
        name = item["metabolite"]
        sign = item["utilization activity"]
        chem_id = str(item.get("Chebi-ID") or "")
        chemical = f"CHEBI:{chem_id}" if chem_id else ""
        refs = [
            (j, ref) for j, ref in enumerate(record["Reference"]) if ref.get("@id") == item["@ref"]
        ]
        if len(refs) != 1 or refs[0][1].get("doi/url") != DOI:
            raise ValueError(f"Unresolved field reference, record {ident} utilization item {index}")
        match = cells.get(name.casefold())
        evidence = "native_label"
        if not match and (chem_id, name) in TABLE_NAMES:
            lookup, evidence = TABLE_NAMES[chem_id, name]
            match = cells.get(lookup.casefold())
        label, value = (match[0], match[1][column - 1]) if match else ("", "")
        yield (
            ident,
            strain,
            index,
            chemical,
            name,
            sign,
            refs[0][0],
            item["@ref"],
            DOI,
            page - 3,
            page + 2339,
            column,
            size,
            label,
            value,
            ";".join(producer.get((ident, chemical), [])),
            ";".join(release.get((ident, chemical), [])),
            evidence if match else "no_matching_table_label",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pdf", "raw", "producer", "release", "chemical-nodes", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--record", type=int, choices=sorted(RECORDS), help="Run one source-record pilot"
    )
    args = parser.parse_args()
    ids = {args.record} if args.record else set(RECORDS)
    check_names(args.chemical_nodes)
    records = native_records(args.raw, ids)
    tables = paper_rows(args.pdf)
    producer = index_endpoints(args.producer, PRODUCER_SHA, ids, release=False)
    release = index_endpoints(args.release, EDGE_MEMBER_SHA, ids, release=True)
    rows = [
        row
        for ident in sorted(ids)
        for row in field_rows(ident, records[ident], tables, producer, release)
    ]
    with args.output.open("x", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle, delimiter="\t", lineterminator="\n")
        out.writerow(COLUMNS)
        out.writerows(rows)


if __name__ == "__main__":
    main()
