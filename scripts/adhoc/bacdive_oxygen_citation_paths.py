"""Compare citation routes for September BacDive facultative-anaerobe edges.

Inputs: pinned release, supplier, raw records, eligibility bitmap and citation
databases. Output: a private JSON report. EdgeMech coverage, 2026-12-13.
"""

import argparse
import hashlib
import json
import sqlite3
import zlib
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries

RELEASE = "data/merged/20260929/merged-kg_edges.tsv"
PRODUCER = "data/transformed/bacdive/edges.tsv"
SCOPE = "selected-review-scope-v1/selected-scope-manifest.json"
CATALOG = "doi-full.sqlite"
FIELD_MAP = "field-citation-map-union-seven-782-20261212-v2/lookup.sqlite"
PINS = {
    RELEASE: "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
    PRODUCER: "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    SCOPE: "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8",
    CATALOG: "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8",
    FIELD_MAP: "98caabb784646acb61f77b0f461a718a596835340b8ba17234ef63f466539230",
}
PILOT = "kgmicrobe.strain:bacdive_164731"
VALUE = "facultative anaerobe"


def verified_edge_rows(path, expected, byte_match, fields_match):
    rows = []
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        for line, raw in enumerate(stream, 2):
            digest.update(raw)
            if not byte_match(raw):
                continue
            cells = dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            if fields_match(cells):
                rows.append((line, hashlib.sha256(raw).hexdigest(), cells))
    if digest.hexdigest() != expected:
        raise ValueError(f"Wrong edge stream: {path.name}")
    return columns, rows


def edge_rows(path, expected, pilot):
    return verified_edge_rows(
        path, expected,
        lambda raw: b"\tbiolink:has_phenotype\tMETPO:1000605\t" in raw,
        lambda cells: (
            cells["predicate"] == "biolink:has_phenotype"
            and cells["object"] == "METPO:1000605"
            and cells["primary_knowledge_source"] == "infores:bacdive"
            and (not pilot or cells["subject"] == PILOT)
        ),
    )


def selected_ordinals(manifest, ordinals, expected):
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Input differs: {manifest.name}")
    scope = json.loads(raw)
    parts = scope["partitions"]
    ends = [part["last"] for part in parts]
    cache = {}
    eligible = set()
    for ordinal in ordinals:
        part = parts[bisect_left(ends, ordinal)]
        first = part["first"]
        if first not in cache:
            compressed = (manifest.parent / part["file"]).read_bytes()
            bits = zlib.decompress(compressed)
            if (hashlib.sha256(compressed).hexdigest(), hashlib.sha256(bits).hexdigest()) != (
                part["sha256"],
                part["bitmap_sha256"],
            ):
                raise ValueError(f"Invalid scope shard: {first}")
            cache[first] = bits
        byte, bit = divmod(ordinal - first, 8)
        if cache[first][byte] & (1 << bit):
            eligible.add(ordinal)
    return eligible


@contextmanager
def verified_database(path, expected):
    """Query just the authenticated main-file image, independent of live SQLite sidecars."""
    with TemporaryDirectory(prefix="edgemech-oxygen-") as directory:
        snapshot = Path(directory).resolve() / "snapshot.sqlite"
        digest = hashlib.sha256()
        with path.open("rb") as source, snapshot.open("xb") as target:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                target.write(chunk)
        if digest.hexdigest() != expected:
            raise ValueError(f"Input differs: {path.name}")
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            yield db


def values_at(obj, field, pointer):
    value = obj.get(field)
    if isinstance(value, list):
        for i, item in enumerate(value):
            if isinstance(item, str) and item.strip() == VALUE:
                yield f"{pointer}/{field}/{i}"
    elif isinstance(value, str) and value.strip() == VALUE:
        yield f"{pointer}/{field}"


def source_positions(record, index):
    base = f"/{index}"
    for path, general in nested_entries(record, "General", base):
        for position in values_at(general, "keywords", path):
            yield "keyword", position, general.get("@ref")
    for path, section in nested_entries(record, "Physiology and metabolism", base):
        for owner, item in nested_entries(section, "oxygen tolerance", path):
            for position in values_at(item, "oxygen tolerance", owner):
                yield "structured", position, item.get("@ref", section.get("@ref"))


def positions_with_citations(db, record, index):
    return resolve_position_references(db, record, index, source_positions(record, index))


def resolve_position_references(db, record, index, native_positions):
    references = defaultdict(list)
    for pointer, entry in nested_entries(record, "Reference", f"/{index}"):
        if entry.get("@id") is not None:
            references[str(entry["@id"])].append(pointer)
    doi_by_reference = defaultdict(set)
    for ref, doi in db.execute(
        "SELECT reference_pointer,normalized_doi FROM doi_occurrences "
        "WHERE record_index=? AND role='reference_doi'",
        (index,),
    ):
        doi_by_reference[ref].add(doi)
    positions = []
    for route, pointer, ref in native_positions:
        ids = ref if isinstance(ref, list) else [ref]
        targets = []
        for item in ids:
            refs = references.get(str(item), [])
            targets.append(
                {
                    "native_ref": item,
                    "numbered_items": [
                        {"pointer": p, "typed_dois": sorted(doi_by_reference[p])} for p in refs
                    ],
                }
            )
        positions.append({"route": route, "pointer": pointer, "references": targets})
    return positions


def audit(kg, evidence, pilot):
    _, physical = edge_rows(kg / RELEASE, PINS[RELEASE], pilot)
    columns, supplied = edge_rows(kg / PRODUCER, PINS[PRODUCER], pilot)
    suppliers = defaultdict(list)
    for line, _, fields in supplied:
        suppliers[tuple(fields[c] for c in columns)].append(line)
    selected = selected_ordinals(
        evidence / SCOPE, (line - 1 for line, _, _ in physical), PINS[SCOPE]
    )
    subjects = {fields["subject"] for line, _, fields in physical if line - 1 in selected}
    native = defaultdict(list)
    with verified_database(evidence / CATALOG, PINS[CATALOG]) as db:
        for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
            subject = f"kgmicrobe.strain:bacdive_{record['General']['BacDive-ID']}"
            if subject in subjects:
                native[subject].append(
                    {"index": index, "positions": positions_with_citations(db, record, index)}
                )
    rows = []
    counts = Counter()
    with verified_database(evidence / FIELD_MAP, PINS[FIELD_MAP]) as db:
        for line, digest, fields in physical:
            ordinal = line - 1
            if ordinal not in selected:
                continue
            producer_lines = suppliers.get(tuple(fields[c] for c in columns))
            if not producer_lines:
                raise ValueError(f"Missing supplier preimage for {ordinal}")
            records = native[fields["subject"]]
            positions = [pos for rec in records for pos in rec["positions"]]
            route = "+".join(sorted({pos["route"] for pos in positions})) or "no literal match"
            keys = sorted(
                {
                    doi
                    for pos in positions
                    for ref in pos["references"]
                    for item in ref["numbered_items"]
                    for doi in item["typed_dois"]
                }
            )
            strict = sorted(
                {
                    doi
                    for (doi,) in db.execute(
                        "SELECT doi FROM lookup WHERE ordinal=? AND row_sha256=? AND sole_or_all=1",
                        (ordinal, digest),
                    )
                }
            )
            counts[route] += 1
            rows.append(
                {
                    "ordinal": ordinal,
                    "row_sha256": digest,
                    "producer_lines": producer_lines,
                    "raw_records": records,
                    "route": route,
                    "candidate_dois": keys,
                    "existing_strict_dois": strict,
                }
            )
    return {
        "physical": len(physical),
        "eligible": len(rows),
        "eligible_route_counts": counts,
        "distinct_candidate_dois": len({doi for row in rows for doi in row["candidate_dois"]}),
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    result = audit(args.kg.resolve(), args.evidence.resolve(), args.pilot)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, separators=(",", ":"), ensure_ascii=False)
        stream.write("\n")
