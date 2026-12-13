"""Compare frozen BacDive acid observations with Long and Gu's tables.

EdgeMech review coverage, 2026-12-13. Inputs are a pinned publisher PDF, the
BacDive JSON array, source-qualified pairs and LF-preserving numbered release
rows. Output is one local TSV keyed by original occurrence. This compares
source statements; it does not allocate reviews or change the release. The
default negative run takes its original compressed pair table. For --positive,
--pairs is the frozen seven-source SQLite lookup, and --numbered-release is the
positive cohort. Positive output appends the native activity to the table result.
"""

import argparse
import csv
import gzip
import hashlib
import json
import mmap
import re
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

DOI = "10.1099/ijsem.0.003474"
PDF_SHA = "107e086761c9b52d27f5cd5c30139f54378aae9ceac9e4cfb453c3c61dc6d6bb"
RAW_SHA = "57344e55e5683d168b735b6f186fd239d5637820d0c1559a210945bca883cea2"
NUMBERED_RELEASE_SHA = "d1fcf6e61409da050ea4da49e4668f7a33b6436d4a1d0b63249ca8b6b8764f33"
POSITIVE_RELEASE_SHA = "e3aa8e2f4b9f565b2a9ee0165950aa3b7f2bafd37a1f12d4bfc6b40065fa71bd"
FIELD_LOOKUP_SHA = "98caabb784646acb61f77b0f461a718a596835340b8ba17234ef63f466539230"
RELEASE_MANIFEST_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
EDGE_MEMBER_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
# Column order and sample size are from the strain keys on printed pp. 2346–2348.
STRAINS = {
    7: [("159-4", 4), ("47-3", 2)],
    8: [("257-1", 5), ("187-3", 5)],
    9: [
        ("220-4", 1),
        ("151-2B", 1),
        ("137-3", 3),
        ("244-4", 1),
        ("218-10", 2),
        ("218-6", 1),
        ("112-3", 5),
    ],
}
WIDTHS = {7: 10, 8: 8, 9: 15}
FIELDS = [
    "ordinal",
    "occurrence_id",
    "row_sha256",
    "bacdive_id",
    "strain",
    "chemical",
    "native_name",
    "utilization_index",
    "reference_index",
    "doi",
    "table",
    "printed_page",
    "column",
    "strain_count",
    "table_row",
    "table_value",
    "comparison",
]


def paper_rows(pdf):
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("Publisher PDF digest differs from the verified edition")
    result = {}
    for page, strains in STRAINS.items():
        body = subprocess.check_output(
            ["pdftotext", "-f", str(page), "-l", str(page), "-layout", str(pdf), "-"],
            encoding="utf-8",
        )
        header, rows = re.split(r"Acid (?:production )?from:", body, maxsplit=1)
        if f"Table {page - 3}." not in header:
            raise ValueError(f"Wrong table on PDF page {page}")
        sizes = [int(n) for n in re.findall(r"\(n\s*=\s*(\d+)\)", header)]
        if sizes[: len(strains)] != [n for _, n in strains]:
            raise ValueError(f"Sample sizes differ on PDF page {page}")
        for column, (strain, _) in enumerate(strains, start=1):
            if not re.search(rf"\b{column},\s+{re.escape(strain)}T\b", header):
                raise ValueError(f"Could not locate {strain} in column {column} on page {page}")
        cells = {}
        acid_section, end, _ = rows.partition("Hydrolysis of aesculin")
        if not end:
            raise ValueError(f"Unrecognized end of acid tests on PDF page {page}")
        for raw in acid_section.splitlines():
            line = raw.strip()
            if not line or line.isdigit() or line.startswith("Long and Gu,"):
                continue
            parts = re.split(r"\s{2,}", line)
            if len(parts) != WIDTHS[page] + 1:
                raise ValueError(f"Unexpected cell count on page {page}: {line}")
            label, *values = parts
            if label.casefold() in cells:
                raise ValueError(f"Duplicate acid test on page {page}: {label}")
            cells[label.casefold()] = (label, values)
        for column, (strain, size) in enumerate(strains, start=1):
            result[strain] = (page, column, size, cells)
    return result


def negative_pairs(pair_file, original):
    with gzip.open(pair_file, "rt", newline="") as handle:
        pairs = {}
        for p in csv.DictReader(handle, delimiter="\t"):
            if p["doi"] != DOI or p["source_class"] != "unique_entry":
                continue
            ordinal = int(p["ordinal"])
            if original is not None and ordinal != original:
                continue
            if ordinal in pairs:
                raise ValueError(f"Duplicate qualified pair for {ordinal}")
            pairs[ordinal] = p
    return pairs


def positive_pairs(pair_file, ordinals):
    with pair_file.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != FIELD_LOOKUP_SHA:
            raise ValueError("Field lookup differs from the verified seven-source database")
    uri = pair_file.resolve().as_uri() + "?mode=ro&immutable=1"
    query = """
        SELECT occurrence_id, row_sha256, qualification, sole_or_all
        FROM lookup WHERE ordinal = ? AND doi = ?
    """
    pairs = {}
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        for ordinal in ordinals:
            matches = conn.execute(query, (ordinal, DOI)).fetchall()
            if (
                len(matches) != 1
                or matches[0]["sole_or_all"] != 1
                or matches[0]["qualification"] != "matched_unique_position"
            ):
                raise ValueError(f"Expected one qualified lookup pair for {ordinal}")
            pairs[ordinal] = matches[0]
    return pairs


def paired_rows(pair_file, release_file, original, positive=False):
    # Both numbered files are small, pinned projections from the full release.
    cohort = release_file.read_bytes()
    expected_sha = POSITIVE_RELEASE_SHA if positive else NUMBERED_RELEASE_SHA
    if hashlib.sha256(cohort).hexdigest() != expected_sha:
        raise ValueError("Numbered release cohort differs from the verified selection")
    selected = []
    for line in cohort.splitlines(keepends=True):
        physical_line, row = line.split(b":", maxsplit=1)
        ordinal = int(physical_line) - 1
        if original is None or ordinal == original:
            selected.append((ordinal, row))
    if positive:
        pairs = positive_pairs(pair_file, (ordinal for ordinal, _ in selected))
    else:
        pairs = negative_pairs(pair_file, original)
    if not pairs:
        raise ValueError("No matching qualified pairs")
    observed = set()
    predicate = "METPO:2000003" if positive else "METPO:2000028"
    for ordinal, row in selected:
        if ordinal not in pairs:
            raise ValueError(f"Missing qualified DOI pair for release original {ordinal}")
        pair = pairs[ordinal]
        digest = hashlib.sha256(row).hexdigest()
        if ordinal in observed or digest != pair["row_sha256"]:
            raise ValueError(f"Duplicate or mismatched physical row for {ordinal}")
        expected_id = occurrence_id(
            manifest_sha256=RELEASE_MANIFEST_SHA,
            member="merged-kg_edges.tsv",
            member_sha256=EDGE_MEMBER_SHA,
            row_number=ordinal,
            row_sha256=digest,
        )
        if pair["occurrence_id"] != expected_id:
            raise ValueError(f"Mismatched occurrence identity for {ordinal}")
        observed.add(ordinal)
        columns = row.decode().rstrip("\n").split("\t")
        if (
            columns[1] != predicate
            or columns[4] != "infores:bacdive"
            or f"doi:{DOI}" not in columns[21].split("|")
        ):
            raise ValueError(f"Wrong source, predicate or release work on {ordinal}")
        match = re.fullmatch(r"kgmicrobe\.strain:bacdive_(\d+)", columns[0])
        if not match:
            raise ValueError(f"Unrecognized strain on {ordinal}")
        yield ordinal, pair, int(match[1]), columns[2]
    if observed != pairs.keys():
        raise ValueError(f"Missing {len(pairs.keys() - observed)} qualified release rows")


def native_records(raw_file, ids):
    """Read complete objects from the frozen line-formatted JSON array."""
    pattern = rb'"BacDive-ID": (' + b"|".join(str(i).encode() for i in sorted(ids)) + rb")\b"
    with (
        raw_file.open("rb") as handle,
        mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as raw,
    ):
        if hashlib.sha256(raw).hexdigest() != RAW_SHA:
            raise ValueError("BacDive source differs from the verified frozen archive")
        found = {}
        for match in re.finditer(pattern, raw):
            ident = int(match[1])
            start = raw.rfind(b"\n{\n", 0, match.start())
            if start == -1 and not raw[:3] == b"[{\n":
                raise ValueError(f"Unrecognized JSON record start for {ident}")
            begin = start + 1 if start >= 0 else 1
            end = raw.find(b"\n},\n{", match.end())
            last = raw.find(b"\n}]", match.end()) if end == -1 else end
            if last == -1:
                raise ValueError(f"Unrecognized JSON record end for {ident}")
            record = json.loads(raw[begin : last + 2])
            if ident in found or record["General"]["BacDive-ID"] != ident:
                raise ValueError(f"Incorrect raw identity for {ident}")
            found[ident] = record
    if found.keys() != ids:
        raise ValueError("Some selected BacDive records are missing")
    return found


def compare(source_rows, records, tables, positive=False):
    activity = "+" if positive else "-"
    sign = "positive" if positive else "negative"
    for ordinal, pair, ident, chemical in source_rows:
        record = records[ident]
        strain = record["Name and taxonomic classification"]["strain designation"]
        entries = record["Physiology and metabolism"]["metabolite utilization"]
        fields = [
            (i, item)
            for i, item in enumerate(entries)
            if chemical == f"CHEBI:{item.get('Chebi-ID')}"
            and item.get("kind of utilization tested") == "builds acid from"
            and item.get("utilization activity") == activity
        ]
        if len(fields) != 1:
            raise ValueError(
                f"Expected exactly one {sign} field for {ordinal}, found {len(fields)}"
            )
        i, item = fields[0]
        refs = [j for j, ref in enumerate(record["Reference"]) if ref.get("@id") == item["@ref"]]
        if len(refs) != 1 or record["Reference"][refs[0]].get("doi/url") != DOI:
            raise ValueError(f"Could not establish unique immediate paper for {ordinal}")
        page, col, n, cells = tables[strain]
        label = item["metabolite"]
        match = cells.get(label.casefold())
        name, value, status = "", "", "no_exact_table_label"
        if match:
            name, values = match
            value = values[col - 1]
            if value == "–":
                status = "negative"
            elif value in {"+", "+w"}:
                status = (
                    {"+": "positive", "+w": "weak_positive"}[value]
                    if positive
                    else "positive_or_weak"
                )
            elif value == "d":
                status = "variable"
            else:
                raise ValueError(f"Unrecognized study-column symbol {value!r} on {ordinal}")
            status = ("singleton_" if n == 1 else "group_") + status
        result = [
            ordinal,
            pair["occurrence_id"],
            pair["row_sha256"],
            ident,
            strain,
            chemical,
            label,
            i,
            refs[0],
            DOI,
            page - 3,
            page + 2339,
            col,
            n,
            name,
            value,
            status,
        ]
        if positive:
            result.append(item["utilization activity"])
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "raw", "pairs", "numbered-release", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--original", type=int, help="Run one physical original as a pilot")
    parser.add_argument(
        "--positive",
        action="store_true",
        help="Use the positive cohort and frozen SQLite field lookup",
    )
    args = parser.parse_args()
    source = list(paired_rows(args.pairs, args.numbered_release, args.original, args.positive))
    records = native_records(args.raw, {ident for _, _, ident, _ in source})
    rows = list(compare(source, records, paper_rows(args.pdf), args.positive))
    with args.output.open("x", newline="") as handle:
        out = csv.writer(handle, delimiter="\t", lineterminator="\n")
        out.writerow([*FIELDS, "native_activity"] if args.positive else FIELDS)
        out.writerows(rows)


if __name__ == "__main__":
    main()
