"""Compare BacDive literal DOI fields with archived MED titles (EdgeMech #321, 2026-12-13).

Inputs are the frozen raw array, literal-position Parquet, and field MED archive.
Outputs are local bibliographic comparison tables only. No provider calls are made.
"""

import argparse
import csv
import hashlib
import html
import json
import re
import tempfile
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

POSITIONS_SHA = "c5de277273e2ac143f2423a2eec985ab8ea28274ff43028c53391385be3eb0fa"
MED_SHA = "96f44958a3cb07306ccf33495a6c83a4b2379a0df856d4b2d6860f3e28cf9ff2"
ARRAY_INDEX = r"(?:0|[1-9][0-9]*)"
ROLE_POINTERS = {
    "reference_doi": re.compile(rf"/{ARRAY_INDEX}/Reference(?:/{ARRAY_INDEX})?/doi~1url"),
    "bibliography_doi": re.compile(
        rf"/{ARRAY_INDEX}/External links(?:/{ARRAY_INDEX})?/literature(?:/{ARRAY_INDEX})?/DOI"
    ),
}
POSITION_COLUMNS = [
    "record_index",
    "bacdive_id",
    "pointer",
    "role",
    "raw_token",
    "normalized_doi",
    "start_char",
    "end_char",
    "reference_id",
]
OUTPUT_COLUMNS = [
    "record_index",
    "bacdive_id",
    "pointer",
    "role",
    "reference_id",
    "literal_doi",
    "native_title_sha256",
    "native_pmid",
    "med_pmid",
    "med_position",
    "title_status",
    "pmid_status",
    "other_title_doi",
    "reciprocal",
]


def title_key(value):
    if not isinstance(value, str):
        return ""
    text = html.unescape(value)
    text = re.sub(r"</?(?:i|b|sup|sub|em|strong|italic|bold)>", "", text, flags=re.I)
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def verify_file(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Input digest mismatch: {path}")


def load_med(path, additional=()):
    works = defaultdict(dict)

    def add_page(data, locator):
        page = json.loads(data)
        for offset, row in enumerate(page["resultList"]["result"]):
            title = title_key(row.get("title"))
            if row.get("source") == "MED" and row.get("doi") and title and row.get("id"):
                key = row["doi"].strip().lower()
                works[key].setdefault((str(row["id"]), title), f"{locator}#{offset}")

    for digest, source in [(MED_SHA, path), *additional]:
        verify_file(source, digest)
        if zipfile.is_zipfile(source):
            with zipfile.ZipFile(source) as archive:
                members = [m for m in archive.namelist() if m.lower().endswith(".json")]
                if not members:
                    raise ValueError(f"No retained response pages in {source}")
                if len(members) != len(set(members)):
                    raise ValueError(f"Duplicate response page names in {source}")
                for member in sorted(members):
                    if not re.fullmatch(r"(?:responses/)?[0-9a-f]{64}\.json", member):
                        raise ValueError(f"Unrecognized response page in {source}: {member}")
                    locator = member if digest == MED_SHA else f"sha256:{digest}/{member}"
                    add_page(archive.read(member), locator)
        else:
            add_page(source.read_bytes(), f"sha256:{digest}")
    return works


def resolve_item(record, position):
    pattern = ROLE_POINTERS.get(position["role"])
    if pattern is None or not pattern.fullmatch(position["pointer"]):
        raise ValueError(f"Citation role mismatch at {position['pointer']}")
    parts = [
        part.replace("~1", "/").replace("~0", "~") for part in position["pointer"].split("/")[1:]
    ]
    if (
        parts[0] != str(position["record_index"])
        or record["General"]["BacDive-ID"] != position["bacdive_id"]
    ):
        raise ValueError("Record identity differs from the sealed locator")
    item = record
    for part in parts[1:-1]:
        item = item[int(part)] if isinstance(item, list) else item[part]
    value = item[parts[-1]]
    if value[position["start_char"] : position["end_char"]] != position["raw_token"]:
        raise ValueError(f"Literal token mismatch at {position['pointer']}")
    if position["role"] == "reference_doi" and (
        "@id" not in item or str(item["@id"]) != str(position["reference_id"])
    ):
        raise ValueError(f"Reference ID mismatch at {position['pointer']}")
    return item


def compare_record(record, positions, works):
    titles = defaultdict(set)
    for p in positions:
        doi = p["normalized_doi"]
        versions = works.get(doi, {})
        if len(versions) == 1:
            _, title = next(iter(versions))
            titles[title].add(doi)
    result = []
    directions = set()
    for p in positions:
        item = resolve_item(record, p)
        doi = p["normalized_doi"]
        title = title_key(item.get("title"))
        raw_pmid = item.get("pubmed" if p["role"] == "reference_doi" else "Pubmed-ID")
        raw_pmid = "" if raw_pmid is None else str(raw_pmid).strip()
        versions = works.get(doi, {})
        med_pmid = location = other = ""
        pmid_status = "no_unique_med"
        if len(versions) == 1:
            (med_pmid, med_title), location = next(iter(versions.items()))
            status = (
                "title_missing"
                if not title
                else ("title_matches" if title == med_title else "title_differs")
            )
            pmid_status = (
                ("matches" if med_pmid == raw_pmid else "differs") if raw_pmid else "native_missing"
            )
            alternatives = titles.get(title, set()) - {doi}
            if status == "title_differs" and len(alternatives) == 1:
                other = next(iter(alternatives))
                if pmid_status == "matches" and p["role"] == "reference_doi":
                    directions.add((doi, other))
        else:
            status = "multiple_med_identities" if versions else "no_retained_med_title"
        result.append(
            dict(
                record_index=p["record_index"],
                bacdive_id=p["bacdive_id"],
                pointer=p["pointer"],
                role=p["role"],
                reference_id=p["reference_id"],
                literal_doi=doi,
                native_title_sha256=hashlib.sha256(title.encode()).hexdigest() if title else "",
                native_pmid=raw_pmid,
                med_pmid=med_pmid,
                med_position=location,
                title_status=status,
                pmid_status=pmid_status,
                other_title_doi=other,
            )
        )
    for row in result:
        edge = row["literal_doi"], row["other_title_doi"]
        row["reciprocal"] = int(
            row["role"] == "reference_doi"
            and row["pmid_status"] == "matches"
            and edge in directions
            and edge[::-1] in directions
        )
    return result


def write_key_roles(directory):
    """Compare observed title sets between native roles, retaining every DOI key."""
    with duckdb.connect() as db:
        db.read_csv(
            str(directory / "positions.tsv"), sep="\t", header=True, all_varchar=True
        ).create_view("positions")
        results = db.sql("""
            WITH titles AS (
                SELECT literal_doi, native_title_sha256,
                       count(*) FILTER (WHERE role='reference_doi') AS numbered,
                       count(*) FILTER (WHERE role='bibliography_doi') AS bibliography
                FROM positions GROUP BY ALL
            ), counts AS (
                SELECT literal_doi, sum(numbered) AS numbered_positions,
                       sum(bibliography) AS bibliography_positions,
                       sum(numbered + bibliography) FILTER (WHERE native_title_sha256 IS NULL) AS untitled,
                       count(native_title_sha256) FILTER (WHERE numbered>0) AS numbered_titles,
                       count(native_title_sha256) FILTER (WHERE bibliography>0) AS bibliography_titles,
                       count(native_title_sha256) FILTER (WHERE numbered>0 AND bibliography>0) AS shared_titles
                FROM titles GROUP BY literal_doi
            )
            SELECT * EXCLUDE(untitled), coalesce(untitled, 0) AS untitled_positions,
                CASE WHEN numbered_positions=0 THEN 'bibliography_only'
                     WHEN bibliography_positions=0 THEN 'numbered_only'
                     WHEN least(numbered_titles,bibliography_titles)=0 THEN 'missing_titles_in_a_role'
                     WHEN numbered_titles=shared_titles AND bibliography_titles=shared_titles THEN 'same_nonempty_title_sets'
                     WHEN shared_titles>0 THEN 'partial_overlap'
                     ELSE 'disjoint_titles' END AS role_comparison
            FROM counts ORDER BY literal_doi
        """)
        counts = Counter()
        with (directory / "key-roles.tsv").open("x", newline="") as stream:
            writer = csv.writer(stream, dialect="excel-tab", lineterminator="\n")
            writer.writerow(results.columns)
            for row in results.fetchall():
                writer.writerow(row)
                counts[row[-1]] += 1
    return dict(counts)


def audit(raw, positions, med, directory, only_record, additional=()):
    verify_file(positions, POSITIONS_SHA)
    works = load_med(med, additional)
    fields = defaultdict(list)
    filters = None if only_record is None else [("bacdive_id", "=", only_record)]
    table = pq.read_table(positions, columns=POSITION_COLUMNS, filters=filters)
    for batch in table.to_batches(8192):
        for p in batch.to_pylist():
            fields[p["record_index"]].append(p)
    if not fields:
        raise ValueError("No literal DOI positions for the selection")
    stats = Counter()
    role_stats = Counter()
    reciprocal_records = set()
    visited = 0
    with (
        (directory / "positions.tsv").open("x", newline="") as full,
        (directory / "reciprocal.tsv").open("x", newline="") as hits,
    ):
        all_rows = csv.DictWriter(full, OUTPUT_COLUMNS, dialect="excel-tab", lineterminator="\n")
        hit_rows = csv.DictWriter(hits, OUTPUT_COLUMNS, dialect="excel-tab", lineterminator="\n")
        all_rows.writeheader()
        hit_rows.writeheader()
        for index, rec in iter_records(raw):
            selected = fields.pop(index, None)
            if selected is None:
                continue
            visited += 1
            for row in compare_record(rec, selected, works):
                all_rows.writerow(row)
                stats[row["title_status"]] += 1
                role_stats[row["role"]] += 1
                if row["reciprocal"]:
                    hit_rows.writerow(row)
                    reciprocal_records.add(row["bacdive_id"])
    if fields or sum(stats.values()) != table.num_rows:
        raise ValueError("Incomplete physical replay")
    summary = dict(
        only_record=only_record,
        literal_positions=table.num_rows,
        visited_records=visited,
        literal_doi_keys=len(table.column("normalized_doi").unique()),
        title_status=dict(stats),
        roles=dict(role_stats),
        native_key_roles=write_key_roles(directory),
        reciprocal_records=len(reciprocal_records),
        raw_sha256=RAW_SHA,
        position_sha256=POSITIONS_SHA,
        med_zip_sha256=MED_SHA,
        scope="Exact normalized titles in the retained field MED responses. Reciprocal candidates require two numbered items in one record and agreement of each literal DOI and PMID with MED.",
    )
    if additional:
        summary["additional_med_sha256"] = [digest for digest, _ in additional]
        summary["scope"] = (
            "Exact normalized titles from the supplied, digest-verified MED inputs. "
            "Reciprocal candidates require two numbered items in one record and "
            "agreement of each literal DOI and PMID with MED."
        )
    (directory / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "positions", "med", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--only-record", type=int)
    parser.add_argument(
        "--additional-med",
        nargs=2,
        action="append",
        default=[],
        metavar=("SHA256", "PATH"),
        help="Include a MED JSON response or a ZIP of hash-named JSON pages with this SHA-256.",
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output path already exists")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp) / "audit"
        stage.mkdir()
        additional = [(digest, Path(path)) for digest, path in args.additional_med]
        audit(args.raw, args.positions, args.med, stage, args.only_record, additional)
        stage.rename(args.output)


if __name__ == "__main__":
    main()
