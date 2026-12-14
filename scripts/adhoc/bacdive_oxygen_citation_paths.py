"""Compare numbered citation routes for selected September BacDive oxygen phenotype classes.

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

from kg_microbe_curation.identity import occurrence_id
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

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
DEFAULT_OBJECT = "METPO:1000605"
AEROBIC_OBJECT = "METPO:1000602"
ANAEROBIC_OBJECT = "METPO:1000603"
FACULTATIVE_AEROBIC_OBJECT = "METPO:1000608"
AEROTOLERANT_OBJECT = "METPO:1000609"
MICROAEROTOLERANT_OBJECT = "METPO:1000610"
OXYGEN_LITERALS = {DEFAULT_OBJECT: VALUE, AEROBIC_OBJECT: "aerobe", ANAEROBIC_OBJECT: "anaerobe",
                   FACULTATIVE_AEROBIC_OBJECT: "facultative aerobe", AEROTOLERANT_OBJECT: "aerotolerant",
                   MICROAEROTOLERANT_OBJECT: "microaerotolerant"}
PILOT_ORDINALS = {DEFAULT_OBJECT: 5926416, AEROBIC_OBJECT: 5954674, ANAEROBIC_OBJECT: 4420511,
                  FACULTATIVE_AEROBIC_OBJECT: 5734787, AEROTOLERANT_OBJECT: 4374264,
                  MICROAEROTOLERANT_OBJECT: 5832654}
PILOT_SUBJECTS = {DEFAULT_OBJECT: PILOT, AEROBIC_OBJECT: "kgmicrobe.strain:bacdive_166208",
                  ANAEROBIC_OBJECT: "kgmicrobe.strain:bacdive_140884",
                  FACULTATIVE_AEROBIC_OBJECT: "kgmicrobe.strain:bacdive_157132",
                  AEROTOLERANT_OBJECT: "kgmicrobe.strain:bacdive_140294",
                  MICROAEROTOLERANT_OBJECT: "kgmicrobe.strain:bacdive_159830"}
MANIFEST_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"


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


def edge_rows(path, expected, pilot, endpoint=DEFAULT_OBJECT):
    target = endpoint.encode()
    return verified_edge_rows(
        path, expected,
        lambda raw: target in raw,
        lambda cells: (
            cells["predicate"] == "biolink:has_phenotype"
            and cells["object"] == endpoint
            and cells["primary_knowledge_source"] == "infores:bacdive"
            and (not pilot or cells["subject"] == PILOT_SUBJECTS[endpoint])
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


def values_at(obj, field, pointer, literal=VALUE, *, keyword_casefold=False):
    def matches(item):
        if not isinstance(item, str):
            return False
        # Structured extraction strips native values, including the shared
        # General tag path. The independent General writer lowercases its tag.
        return item.strip() == literal or (keyword_casefold and item.lower() == literal)

    value = obj.get(field)
    if isinstance(value, list):
        for i, item in enumerate(value):
            if matches(item):
                yield f"{pointer}/{field}/{i}"
    elif matches(value):
        yield f"{pointer}/{field}"


def source_positions(record, index, endpoint=DEFAULT_OBJECT):
    base = f"/{index}"
    literal = OXYGEN_LITERALS[endpoint]
    for path, general in nested_entries(record, "General", base):
        for position in values_at(
            general, "keywords", path, literal,
            keyword_casefold=(endpoint in (AEROBIC_OBJECT, ANAEROBIC_OBJECT, AEROTOLERANT_OBJECT,
                                           MICROAEROTOLERANT_OBJECT))
        ):
            yield "keyword", position, general.get("@ref")
    for path, section in nested_entries(record, "Physiology and metabolism", base):
        for owner, item in nested_entries(section, "oxygen tolerance", path):
            for position in values_at(item, "oxygen tolerance", owner, literal):
                yield "structured", position, item.get("@ref", section.get("@ref"))


def positions_with_citations(db, record, index, endpoint=DEFAULT_OBJECT):
    return resolve_position_references(db, record, index, source_positions(record, index, endpoint))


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


def audit(kg, evidence, pilot, endpoint=DEFAULT_OBJECT):
    manifest = (kg / RELEASE).with_name("manifest.json")
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
        raise ValueError("Unexpected frozen release manifest")
    _, physical = edge_rows(kg / RELEASE, PINS[RELEASE], pilot, endpoint)
    if pilot:
        physical = [row for row in physical if row[0] - 1 == PILOT_ORDINALS[endpoint]]
        if len(physical) != 1:
            raise ValueError("Missing physical oxygen pilot")
    columns, supplied = edge_rows(kg / PRODUCER, PINS[PRODUCER], pilot, endpoint)
    suppliers = defaultdict(list)
    for line, digest, fields in supplied:
        suppliers[tuple(fields[c] for c in columns)].append((line, digest))
    selected = selected_ordinals(
        evidence / SCOPE, (line - 1 for line, _, _ in physical), PINS[SCOPE]
    )
    if pilot and PILOT_ORDINALS[endpoint] not in selected:
        raise ValueError("Oxygen pilot outside signed eligibility")
    subjects = {fields["subject"] for line, _, fields in physical if line - 1 in selected}
    native = defaultdict(list)
    with verified_database(evidence / CATALOG, PINS[CATALOG]) as db:
        for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
            subject = f"kgmicrobe.strain:bacdive_{record['General']['BacDive-ID']}"
            if subject in subjects:
                native[subject].append(
                    {"index": index, "positions": positions_with_citations(db, record, index, endpoint)}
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
            occurrence = occurrence_id(
                manifest_sha256=MANIFEST_SHA, member=Path(RELEASE).name, member_sha256=PINS[RELEASE],
                row_number=ordinal, row_sha256=digest,
            )
            records = native[fields["subject"]]
            if endpoint != DEFAULT_OBJECT and len(records) != 1:
                raise ValueError(f"Expected one native record for {ordinal}")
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
            prior = list(db.execute(
                "SELECT occurrence_id,row_sha256,doi,sole_or_all FROM lookup WHERE ordinal=?",
                (ordinal,),
            ))
            if any((occ, sha) != (occurrence, digest) for occ, sha, _, _ in prior):
                raise ValueError(f"Conflicting prior field-map identity for {ordinal}")
            strict = sorted({doi for _, _, doi, qualified in prior if qualified})
            counts[route] += 1
            rows.append(
                {
                    "ordinal": ordinal,
                    "row_sha256": digest,
                    "producer_lines": [producer for producer, _ in producer_lines],
                    "raw_records": records,
                    "route": route,
                    "candidate_dois": keys,
                    "existing_strict_dois": strict,
                    **({"occurrence_id": occurrence, "release_line": line,
                        "producer_hashes": [sha for _, sha in producer_lines]}
                       if endpoint != DEFAULT_OBJECT else {}),
                }
            )
    return {
        "physical": len(physical),
        "eligible": len(rows),
        "eligible_route_counts": counts,
        "distinct_candidate_dois": len({doi for row in rows for doi in row["candidate_dois"]}),
        "rows": rows,
        **({"endpoint": endpoint, "native_literal": OXYGEN_LITERALS[endpoint],
            "input_sha256": {**PINS, "manifest": MANIFEST_SHA, "raw_records": RAW_SHA}}
           if endpoint != DEFAULT_OBJECT else {}),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--endpoint", choices=OXYGEN_LITERALS, default=DEFAULT_OBJECT)
    args = parser.parse_args()
    result = audit(args.kg.resolve(), args.evidence.resolve(), args.pilot, args.endpoint)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, separators=(",", ":"), ensure_ascii=False)
        stream.write("\n")
