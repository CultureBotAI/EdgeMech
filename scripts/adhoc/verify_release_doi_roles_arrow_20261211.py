"""Cross-check released DOI roles against the September BacDive catalogue, 2026-12-11.

For #321, read pinned physical census shards, eligibility masks, native DOI mentions
and record witnesses. Emit aggregate counts and one bibliographic control on stdout.
Use --pilot first, then omit it to scan all eligible primary BacDive occurrences.
"""

import argparse
import hashlib
import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from edgemech.literature_probe import identifier

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
NATIVE = "89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6"
PILOT = 3063521
PRIMARY = b"infores:bacdive"
DOI_START = ("10.", "doi:", "https://doi.org/", "https://dx.doi.org/")
EMBEDDED_DOI = re.compile(r"10\.[0-9]{4,9}/\S")
STRAIN = re.compile(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")
SOURCE_URL = re.compile(rb"https://bacdive\.dsmz\.de/strain/([1-9][0-9]*)")


def pinned(path, expected):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")
    return payload


def read_table(directory, name, sha, columns):
    return pq.read_table(pa.BufferReader(pinned(directory / name, sha)), columns=columns)


def native_roles(directory):
    manifest = json.loads(pinned(directory / "manifest.json", NATIVE))
    witnesses = read_table(directory, "witnesses.parquet", manifest["witnesses"]["sha256"],
                           ["bacdive_id", "record_index"])
    # The full witness builder requires a physical witness for every raw record.
    indices = defaultdict(set)
    for strain, index in zip(*[c.to_pylist() for c in witnesses.columns], strict=True):
        indices[strain].add(index)
    mentions = read_table(directory, "mentions.parquet", manifest["mentions"]["sha256"],
                          ["record_index", "normalized_doi", "role"])
    roles = defaultdict(set)
    for index, doi, role in zip(*[c.to_pylist() for c in mentions.columns], strict=True):
        roles[index, doi].add(role)
    return indices, roles


def classify(locators, doi, indices, roles):
    if not locators:
        return "no_locator"
    if len(locators) > 1:
        return "multiple_locators"
    matches = indices.get(next(iter(locators)), ())
    if not matches:
        return "missing_record"
    if len(matches) > 1:
        return "duplicate_records"
    return {
        frozenset(): "neither",
        frozenset(["reference_doi"]): "numbered_only",
        frozenset(["bibliography_doi"]): "bibliography_only",
        frozenset(["reference_doi", "bibliography_doi"]): "both",
    }[frozenset(roles.get((next(iter(matches)), doi), ()))]


def publication_keys(value):
    tokens = [item.strip() for item in value.split(b"|")]
    dois = set()
    other_doi_tokens = 0
    for token in tokens:
        candidate = token.decode()
        if candidate.lower().startswith(DOI_START):
            dois.add(identifier(candidate)[1])
        elif EMBEDDED_DOI.search(candidate):
            other_doi_tokens += 1
    return tokens, dois, other_doi_tokens


def locator_ids(endpoints, publications):
    ids = {int(m[1]) for token in endpoints if (m := STRAIN.fullmatch(token))}
    ids.update(int(m[1]) for token in publications if (m := SOURCE_URL.fullmatch(token)))
    return ids


def selected_rows(census_dir, scope_dir, census, scope, pilot):
    fields = ["row_number", "source_row", "row_sha256"]
    for shard, selection in zip(census["partitions"], scope["partitions"], strict=True):
        first, last = shard["first_row"], shard["last_row"]
        if (first, last) != (selection["first"], selection["last"]):
            raise ValueError("Scope and physical partition ordinals differ")
        if pilot and not first <= PILOT <= last:
            continue
        table = read_table(census_dir, shard["path"], shard["sha256"], fields)
        if not table.column("row_number").combine_chunks().equals(pa.array(range(first, last + 1))):
            raise ValueError("Physical ordinals differ from their manifest")
        mask = zlib.decompress(pinned(scope_dir / selection["file"], selection["sha256"]))
        if hashlib.sha256(mask).hexdigest() != selection["bitmap_sha256"]:
            raise ValueError("Decompressed mask differs from selected scope")
        eligible = pa.Array.from_buffers(pa.bool_(), len(table), [None, pa.py_buffer(mask)])
        if pilot:
            eligible = pc.and_(eligible, pc.equal(table["row_number"], PILOT))
        # A cheap substring filter precedes the byte-exact source-column comparison.
        has_source = pc.match_substring(table["source_row"], pattern="\tinfores:bacdive\t")
        subset = table.filter(pc.and_(eligible, has_source))
        yield from zip(*[c.to_pylist() for c in subset.columns], strict=True)


def measure(census_dir, scope_dir, native_dir, pilot):
    census = json.loads(pinned(census_dir / "census-manifest.json", CENSUS))
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    indices, roles = native_roles(native_dir)
    header = census["source"]["header"]
    source, publications, subject, obj = map(header.index,
        ("primary_knowledge_source", "publications", "subject", "object"))
    eligible_rows = doi_rows = 0
    other_doi_tokens = 0
    pair_roles = Counter()
    cardinalities = Counter()
    per_work = defaultdict(Counter)
    control = None
    for ordinal, raw, row_hash in selected_rows(census_dir, scope_dir, census, scope, pilot):
        cells = raw.rstrip(b"\r\n").split(b"\t")
        if cells[source] != PRIMARY:
            continue
        eligible_rows += 1
        if b"10." not in cells[publications]:
            continue
        tokens, dois, other_count = publication_keys(cells[publications])
        other_doi_tokens += other_count
        if not dois:
            continue
        if hashlib.sha256(raw).hexdigest() != row_hash:
            raise ValueError(f"Physical-row digest mismatch at {ordinal}")
        doi_rows += 1
        locators = locator_ids((cells[subject], cells[obj]), tokens)
        cardinalities[len(dois)] += 1
        pairing = {doi: classify(locators, doi, indices, roles) for doi in sorted(dois)}
        for doi, role in pairing.items():
            pair_roles[role] += 1
            per_work[doi][role] += 1
        if ordinal == PILOT:
            control = {"ordinal": ordinal, "row_sha256": row_hash, "record_ids": sorted(locators),
                       "roles": pairing}
    if control is None:
        raise ValueError("The physical control was missing")
    return {"scope": "pilot" if pilot else "full", "physical_control": control,
            "eligible_primary_rows": eligible_rows, "rows_with_doi": doi_rows,
            "doi_shaped_tokens_outside_supported_wrappers": other_doi_tokens,
            "distinct_dois": len(per_work), "original_doi_pairs": sum(pair_roles.values()),
            "roles_by_pair": dict(sorted(pair_roles.items())),
            "rows_by_doi_count": dict(sorted(cardinalities.items())),
            "per_doi_role_counts_sha256": hashlib.sha256(
                json.dumps(per_work, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("census", "scope", "native"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    print(json.dumps(measure(args.census, args.scope, args.native, args.pilot),
                     sort_keys=True, indent=2))
