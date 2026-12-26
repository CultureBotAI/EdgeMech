"""Trace eligible BacDive cell-shape occurrences to their field's references, 2026-12-09.

Read the frozen KG-Microbe release, finalized producer, METPO sheet, raw strain
download, eligibility masks and DOI catalog. Write private per-occurrence JSONL
and an aggregate receipt. Each eligible row remains in the scientific review queue.
"""

import argparse
import csv
import gzip
import hashlib
import json
import re
import sqlite3
import sys
import zlib
from bisect import bisect_left
from collections import Counter, defaultdict
from io import StringIO
from pathlib import Path

from bacdive_shape_references_20261209 import has_linked_literal, shape_bindings
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verified_bacdive_catalog_20261209 import verified_catalog
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

from edgemech.storage.parquet import file_hash

RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
VERIFIER = "1ae7b69465c191bb9dffff6b5897349ebc796f114c9873a3ae7a2d40fae4ae41"
SHEET = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
FINALIZER = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"
FINGERPRINT = "5445a83540c511026e4a02531083c5292ca3b892a8b750532033388e03b9594f"
PREFIX = re.compile(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")
FILTER = b"\tbiolink:has_phenotype\tMETPO:"


def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Digest mismatch for {path.name}")
    return data


def shape_terms(kg, producer_root, finalizer):
    sheet = checked(kg / "data/raw/metpo_sheet.tsv", SHEET)
    source_path = "data/transformed/ontologies/metpo_nodes.tsv"
    [node_pin] = [r["sha256"] for r in finalizer["inputs"] if r["path"].endswith("/" + source_path)]
    node_data = checked(producer_root / source_path, node_pin)
    nodes = {r["id"]: r for r in csv.DictReader(StringIO(node_data.decode()), delimiter="\t")}
    terms, aliases = set(), {}
    for row in csv.DictReader(StringIO(sheet.decode()), delimiter="\t"):
        if row["parent classes (one strongly preferred)"] != "cell shape":
            continue
        curie = row["ID"]
        if nodes[curie]["name"] != row["label"] or curie in terms:
            raise ValueError("Ambiguous shape term or disagreement with the finalized ontology")
        terms.add(curie)
        for alias in filter(None, row["bacdive keyword synonym"].split("|")):
            if alias not in nodes[curie]["synonym"].split("|") or alias in aliases:
                raise ValueError("Ambiguous or unverified BacDive shape synonym")
            aliases[alias] = curie
    return {t.encode() for t in terms}, aliases


def masks(directory, member_sha):
    scope = json.loads(checked(directory / "selected-scope-manifest.json", SCOPE))
    if scope["release_manifest_sha256"] != RELEASE or scope["edge_member_sha256"] != member_sha:
        raise ValueError("Scope and release differ")
    ends, data = [], []
    for p in scope["partitions"]:
        bitmap = zlib.decompress(checked(directory / p["file"], p["sha256"]))
        width = p["last"] - p["first"] + 1
        if (p["first"] != (ends[-1] if ends else 0) + 1 or width <= 0
                or len(bitmap) != (width + 7) // 8 or digest(bitmap) != p["bitmap_sha256"]
                or (width % 8 and bitmap[-1] >> (width % 8))):
            raise ValueError("Eligibility bitmap differs")
        ends.append(p["last"])
        data.append((p["first"], bitmap))
    return ends, data


def is_eligible(mask, number):
    ends, data = mask
    first, bitmap = data[bisect_left(ends, number)]
    pos = number - first
    return bool(bitmap[pos // 8] & (1 << (pos % 8)))


def scan_edges(stream, header, sha, terms, *, ordinal=None):
    """Yield projected candidates; exhausting the iterator authenticates the whole member."""
    h = hashlib.sha256(header)
    columns = header.rstrip(b"\r\n").split(b"\t")
    if columns[:5] != [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"]:
        raise ValueError("Unexpected TSV schema")
    for number, raw in enumerate(stream, 1):
        h.update(raw)
        if (ordinal is not None and number != ordinal) or FILTER not in raw:
            continue
        cells = raw.rstrip(b"\r\n").split(b"\t")
        if cells[1] == b"biolink:has_phenotype" and cells[2] in terms and cells[4] == b"infores:bacdive":
            yield number, raw, dict(zip(columns, cells, strict=True))
    if h.hexdigest() != sha:
        raise ValueError("Original TSV differs")


def scan_release(kg, config, directory, terms, ordinal, schema):
    member = "merged-kg_edges.tsv"
    spec = config["members"][member]
    member_sha = spec["sha256"]
    eligibility = masks(directory, member_sha)
    selected = []
    excluded = 0
    path = kg / "data/merged/20260929" / member
    with path.open("rb") as stream:
        for n, raw, fields in scan_edges(stream, stream.readline(), member_sha, terms, ordinal=ordinal):
            if not is_eligible(eligibility, n):
                excluded += 1
                continue
            strain = PREFIX.fullmatch(fields[b"subject"])
            row_sha = digest(raw)
            selected.append({
                "row_number": n, "row_sha256": row_sha,
                "occurrence_id": occurrence_id(manifest_sha256=RELEASE, member=member, member_sha256=member_sha,
                                               row_number=n, row_sha256=row_sha),
                "bacdive_id": int(strain[1]) if strain else None, "object": fields[b"object"].decode(),
                "relation": fields[b"relation"].decode(),
                "producer_projection_sha256": digest(b"\t".join(fields[k] for k in schema)),
            })
    if ordinal is not None and not selected:
        raise ValueError("Selected ordinal is outside the eligible cell-shape family")
    return selected, excluded


def field_disposition(relation, producer_rows, raw_hit_count, observations):
    if relation != "RO:0002200":
        return "noncanonical_relation"
    if len(producer_rows) != 1:
        return "producer_row_missing_or_ambiguous"
    if raw_hit_count != 1:
        return "strain_missing_or_ambiguous"
    if not observations:
        return "no_exact_matching_shape_field"
    if any(has_linked_literal(o) for o in observations):
        return "shape_field_with_linked_bibliographic_doi"
    return "shape_field_without_unique_literal_bibliographic_doi"


def index_citations(kg, scope, catalog, verifier, ordinal, output, *, producer_root=None, gzip_stream=None):
    release = json.loads(checked(kg / "data/merged/20260929/manifest.json", RELEASE))
    producer_root = producer_root or kg
    source = producer_root / "data/transformed/bacdive"
    finalizer = json.loads(checked(source / "source_finalization.json", FINALIZER))
    fingerprint = json.loads(checked(source / "source_fingerprint.json", FINGERPRINT))
    for part in release["provenance"]["configured_source_markers"]["bacdive"].split():
        name, short_sha = part.split("=")
        full_sha = fingerprint["schema"]["digest"] if name == "schema" else fingerprint[name]
        if not full_sha.startswith(short_sha):
            raise ValueError("BacDive producer marker differs")
    terms, aliases = shape_terms(kg, producer_root, finalizer)
    producer = defaultdict(list)
    with (gzip.GzipFile(fileobj=gzip_stream) if gzip_stream is not None else (source / "edges.tsv").open("rb")) as stream:
        header = stream.readline()
        schema = header.rstrip(b"\r\n").split(b"\t")
        selected, excluded = scan_release(kg, release, scope, terms, ordinal, schema)
        wanted = {r["producer_projection_sha256"] for r in selected}
        for number, raw, fields in scan_edges(stream, header, finalizer["members"]["edges.tsv"]["sha256"], terms):
            key = digest(b"\t".join(fields[k] for k in schema))
            if key in wanted:
                producer[key].append({"row_number": number, "sha256": digest(raw)})
    bids = {r["bacdive_id"] for r in selected if r["bacdive_id"] is not None}
    verified = json.loads(checked(verifier, VERIFIER))
    if (verified["catalog_sha256"], verified["raw_sha256"]) != (CATALOG, RAW_SHA):
        raise ValueError("DOI catalog identity differs")
    malformed = defaultdict(list)
    for item in verified["malformed_doi_fields"]:
        malformed[item["record_index"]].append(item)
    raw_hits = defaultdict(list)
    with verified_catalog(catalog, CATALOG) as db:
        db.row_factory = sqlite3.Row
        for i, record in iter_records(kg / "data/raw/bacdive_strains.json"):
            bid = record["General"]["BacDive-ID"]
            if type(bid) is not int:
                raise ValueError("Invalid raw strain identifier")
            if bid in bids:
                # shape_bindings validates catalogue identity even for records with no shapes.
                raw_hits[bid].append((i, shape_bindings(record, i, db, malformed, aliases)))
    summary = Counter()
    keys = set()
    lines = bytearray()
    for row in selected:
        rows = producer[row["producer_projection_sha256"]]
        hits = raw_hits[row["bacdive_id"]]
        shapes = hits[0][1].get(row["object"], []) if len(hits) == 1 else []
        reason = field_disposition(row["relation"], rows, len(hits), shapes)
        if reason == "shape_field_with_linked_bibliographic_doi":
            for shape in shapes:
                for link in shape["reference_links"]:
                    if link["resolution"] == "unique":
                        for entry in link["entries"]:
                            keys.update(o["normalized_doi"] for o in entry["doi_occurrences"]
                                        if o["role"] in {"reference_doi", "bibliography_doi"})
        summary[reason] += 1
        row.update(producer_rows=rows, raw_record_indices=[hit[0] for hit in hits],
                   matching_field_observations=shapes, disposition=reason)
        lines.extend(json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    report = {
        "release_manifest_sha256": RELEASE, "scope_sha256": SCOPE, "raw_sha256": RAW_SHA,
        "catalog_sha256": CATALOG, "catalog_verifier_sha256": VERIFIER,
        "metpo_sheet_sha256": SHEET, "producer_finalization_sha256": FINALIZER,
        "term_count": len(terms), "field_alias_count": len(aliases), "ordinal": ordinal,
        "eligible": len(selected), "excluded": excluded, "dispositions": dict(summary),
        "distinct_uniquely_field_linked_bibliographic_dois": len(keys),
        "occurrence_jsonl_sha256": digest(lines), "scientific_review_credit": 0,
        "source_status": "retained_raw_observation_with_exact_value_and_reference_owner",
        "generating_raw_version_certified": False,
    }
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    save_once(output / "occurrences.jsonl", lines)
    if file_hash(output / "occurrences.jsonl") != report["occurrence_jsonl_sha256"]:
        raise ValueError("Persisted occurrence sidecars differ")
    data = encoded(report)
    save_once(output / "summary.json", data)
    checked(output / "summary.json", digest(data))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "scope", "catalog", "verifier", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--ordinal", type=int, help="Choose a single eligible original ordinal before the full run")
    parser.add_argument("--producer-root", type=Path, help="Historical KG root supplying finalized inputs")
    parser.add_argument("--producer-gzip-stdin", action="store_true",
                        help="Stream the original producer TSV as gzip on stdin to avoid a second disk copy")
    args = parser.parse_args()
    print(json.dumps(index_citations(args.kg, args.scope, args.catalog, args.verifier, args.ordinal, args.output,
                                     producer_root=args.producer_root,
                                     gzip_stream=sys.stdin.buffer if args.producer_gzip_stdin else None)))
