"""Check September release publication DOIs against their own BacDive records for #321.

Read the frozen merged edge member, eligibility bitmaps and SQLite citation
catalogue. Write aggregate provenance counts and one physical control (2026-12-11).
Run once with --pilot, reopen its result, then run without --pilot.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from prepare_bacdive_citation_20261208 import digest, encoded, save_once

from edgemech.literature_probe import identifier

MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
CATALOGUE = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
PILOT = 3063521
DOI_PREFIX = ("doi:", "https://doi.org/", "https://dx.doi.org/", "10.")
URL = re.compile(r"https://bacdive\.dsmz\.de/strain/([1-9][0-9]*)")
STRAIN = re.compile(r"kgmicrobe\.strain:bacdive_([1-9][0-9]*)")


def verified_bytes(path, pin):
    data = path.read_bytes()
    if digest(data) != pin:
        raise ValueError(f"Input digest mismatch for {path.name}")
    return data


def scope_bits(directory):
    scope = json.loads(verified_bytes(directory / "selected-scope-manifest.json", SCOPE))
    mask = bytearray()
    for part in scope["partitions"]:
        bits = zlib.decompress(verified_bytes(directory / part["file"], part["sha256"]))
        size = part["last"] - part["first"] + 1
        if (
            digest(bits) != part["bitmap_sha256"]
            or len(bits) != (size + 7) // 8
            or len(mask) * 8 + 1 != part["first"]
        ):
            raise ValueError("Invalid or misaligned eligibility partition")
        mask.extend(bits)
    return scope, mask


def native_index(path):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CATALOGUE:
            raise ValueError("Native DOI catalogue changed")
    records = defaultdict(list)
    roles = defaultdict(set)
    field_linked = set()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        for index, strain in db.execute("SELECT record_index,bacdive_id FROM records"):
            records[strain].append(index)
        query = """
            SELECT d.record_index, d.normalized_doi, d.role, EXISTS(
                SELECT 1 FROM field_reference_links f
                WHERE f.record_index=d.record_index AND f.reference_id=d.reference_id
            ) FROM doi_occurrences d WHERE d.role IN ('reference_doi','bibliography_doi')
        """
        for index, doi, role, linked in db.execute(query):
            key = (index, doi)
            roles[key].add(role)
            if role == "reference_doi" and linked:
                field_linked.add(key)
    return records, roles, field_linked


def compare(member, scope_directory, catalogue, pilot):
    scope, mask = scope_bits(scope_directory)
    records, roles, field_linked = native_index(catalogue)
    counts = Counter()
    pair_roles = Counter()
    work_roles = defaultdict(Counter)
    row_roles = Counter()
    control = None
    member_digest = hashlib.sha256()
    with member.open("rb") as stream:
        header = stream.readline()
        member_digest.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        source, publications, subject, obj = [
            columns.index(name)
            for name in ("primary_knowledge_source", "publications", "subject", "object")
        ]
        last = 0
        for last, row in enumerate(stream, 1):
            member_digest.update(row)
            if (pilot and last != PILOT) or b"\tinfores:bacdive\t" not in row:
                continue
            cells = row.rstrip(b"\r\n").split(b"\t")
            if len(cells) != len(columns):
                raise ValueError(f"Column count changed at row {last}")
            if cells[source] != b"infores:bacdive" or not mask[(last - 1) // 8] & (
                1 << ((last - 1) % 8)
            ):
                continue
            counts["eligible_primary_rows"] += 1
            if b"10." not in cells[publications]:
                continue
            tokens = [value.strip() for value in cells[publications].decode().split("|")]
            dois = {
                identifier(token)[1] for token in tokens if token.lower().startswith(DOI_PREFIX)
            }
            if not dois:
                continue
            counts["rows_with_publication_doi"] += 1
            locators = {int(match[1]) for value in tokens if (match := URL.fullmatch(value))}
            for position in (subject, obj):
                if match := STRAIN.fullmatch(cells[position].decode()):
                    locators.add(int(match[1]))
            indexes = records.get(next(iter(locators)), []) if len(locators) == 1 else []
            results = {}
            for doi in sorted(dois):
                if len(indexes) != 1:
                    role = "unresolved_record"
                else:
                    key = (indexes[0], doi)
                    role = "+".join(sorted(roles.get(key, set()))) or "neither"
                    counts["pairs_with_numbered_id_linked_somewhere_in_record"] += (
                        key in field_linked
                    )
                results[doi] = role
                pair_roles[role] += 1
                work_roles[doi][role] += 1
            row_roles["|".join(sorted(set(results.values())))] += 1
            if last == PILOT:
                control = dict(
                    ordinal=last,
                    physical_sha256=digest(row),
                    record_ids=sorted(locators),
                    publication_doi_to_native_role=results,
                )
    if member_digest.hexdigest() != MEMBER or last != scope["occurrences"]:
        raise ValueError("Physical release identity changed")
    if not control or control["publication_doi_to_native_role"] != {
        "10.1128/msphere.00237-17": "reference_doi"
    }:
        raise ValueError("Barberán physical control differs")
    return dict(
        member_sha256=MEMBER,
        scope_sha256=SCOPE,
        catalogue_sha256=CATALOGUE,
        pilot=pilot,
        physical_control=control,
        counts=counts,
        original_doi_pairs=pair_roles,
        distinct_doi_keys=len(work_roles),
        original_role_sets=row_roles,
        by_doi=work_roles,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("member", "scope", "catalogue", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    result = compare(args.member, args.scope, args.catalogue, args.pilot)
    data = encoded(result)
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Saved report differs from computed bytes")


if __name__ == "__main__":
    main()
