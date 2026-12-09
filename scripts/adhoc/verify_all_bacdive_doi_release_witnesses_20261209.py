"""Verify #321 DOI-mention and release-witness tables directly against original sources.

2026-12-09. Read the frozen BacDive array, original merged release TSV, eligibility
map and saved Parquets. Write a small private readback after checking all raw DOI
positions and independently selecting each strain's preferred eligible release row.
"""

import argparse
import hashlib
import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bacdive_citation_json_20261208 import load_artifact_json
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import (
    CATALOG,
    CATALOG_READBACK,
    CENSUS,
    MEMBER,
    RAW,
    RELEASE,
    SCOPE,
    checked,
)
from prepare_bacdive_citation_20261208 import encoded, save_once
from summarize_bacdive_locator_join_20261209 import PHASES
from verify_bacdive_citation_sidecars_20261208 import iter_records, same_json
from verify_bacdive_doi_catalog_20261209 import source_rows

PILOT_DOI = "10.1099/ijsem.0.000893"
TYPED_REFERENCE_ROLES = {"reference_doi", "bibliography_doi"}
SOURCE_COLS = ("pointer", "role", "raw_token", "start_char", "end_char", "normalized_doi",
               "reference_pointer", "reference_id", "raw_reference_id_json")
ROLES = ("subject", "publications", "object")
DIRECT = re.compile(rb"kgmicrobe[.]strain:bacdive_([1-9][0-9]{0,18})")
PUBLICATION = re.compile(rb"https://bacdive[.]dsmz[.]de/strain/([1-9][0-9]{0,18})")


def parquet_rows(path, sha, columns):
    data = checked(path, sha)
    parquet = pq.ParquetFile(pa.BufferReader(data))
    numeric = {"record_index", "bacdive_id", "start_char", "end_char", "release_ordinal",
               "locator_token_index", "locator_start_char", "locator_end_char"}
    schema = pa.schema([(k, pa.int64() if k in numeric else pa.string()) for k in columns])
    if parquet.schema_arrow != schema:
        raise ValueError("Unexpected Parquet source columns or types")
    for batch in parquet.iter_batches(batch_size=8192):
        yield from batch.to_pylist()


def original_records(raw_path, phase, mentions):
    saved = defaultdict(Counter)
    for row in mentions:
        saved[row["record_index"]][(row["bacdive_id"], *(row[key] for key in SOURCE_COLS))] += 1
    wanted, keys, counts = {}, set(), Counter()
    for index, rec in iter_records(raw_path):
        strain = rec["General"]["BacDive-ID"]
        original = source_rows(index, rec, [])
        obs, refs = original["doi_occurrences"], original["reference_entries"]
        raw_ids = {p: raw_id for p, _, raw_id, _ in refs}
        expected = []
        for ptr, role, token, start, end, doi, ref, ref_id in obs:
            if role in TYPED_REFERENCE_ROLES and (phase == "full" or doi == PILOT_DOI):
                expected.append((strain, ptr, role, token, start, end, doi, ref, ref_id,
                                 raw_ids.get(ref)))
                keys.add(doi)
                counts[role] += 1
        if Counter(expected) != saved.pop(index, Counter()):
            raise ValueError(f"Raw DOI occurrence or reference identity differs at record {index}")
        if expected or phase == "full":
            if strain in wanted:
                raise ValueError("Duplicate original BacDive strain identifier")
            wanted[strain] = index
    if saved:
        raise ValueError("Unexpected raw record in saved mention table")
    return wanted, keys, counts


def original_release(member, scope_dir, wanted, observed_ordinals):
    manifest = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE))
    visible = {}
    best = {}
    member_hash = hashlib.sha256()
    ordinal = 0
    with member.open("rb") as source:
        header = source.readline()
        member_hash.update(header)
        columns = header.rstrip(b"\r\n").decode().split("\t")
        names = {role: columns.index(role) for role in ROLES}
        for part in manifest["partitions"]:
            bits = zlib.decompress(checked(scope_dir / part["file"], part["sha256"]))
            if (hashlib.sha256(bits).hexdigest() != part["bitmap_sha256"]
                    or ordinal + 1 != part["first"]):
                raise ValueError("Invalid frozen eligibility partition")
            for offset in range(part["last"] - ordinal):
                line = source.readline()
                if not line:
                    raise ValueError("Original release member ended before its frozen bound")
                ordinal += 1
                member_hash.update(line)
                if not bits[offset // 8] & (1 << (offset % 8)):
                    continue
                if b"bacdive_" not in line and b"bacdive.dsmz.de/strain/" not in line:
                    continue
                fields = line.rstrip(b"\r\n").split(b"\t")
                for rank, role in enumerate(ROLES):
                    value = fields[names[role]]
                    if b"bacdive" not in value:
                        continue
                    tokens = value.split(b"|") if role == "publications" else (value,)
                    for i, token in enumerate(tokens):
                        match = (PUBLICATION.fullmatch(token.strip(b" ")) if role == "publications"
                                 else DIRECT.fullmatch(token))
                        if not match:
                            continue
                        strain = int(match[1])
                        if strain not in wanted:
                            continue
                        if strain in best and (rank, ordinal, i) >= best[strain][:3]:
                            continue
                        value = token.decode()
                        start = len(b"|".join(tokens[:i]).decode()) + int(i > 0)
                        start += len(value) - len(value.lstrip(" "))
                        literal = value.strip(" ") if role == "publications" else value
                        best[strain] = (rank, ordinal, i, role, literal, start, start + len(literal))
                if ordinal in observed_ordinals:
                    row_sha = hashlib.sha256(line).hexdigest()
                    visible[ordinal] = (row_sha, occurrence_id(
                        manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                        row_number=ordinal, row_sha256=row_sha,
                    ))
        if source.read(1) or member_hash.hexdigest() != MEMBER or ordinal != manifest["occurrences"]:
            raise ValueError("Original merged file size, row count or hash differs")
    if set(best) != wanted.keys() or visible.keys() != observed_ordinals:
        raise ValueError("Missing eligible strain locator or invalid release ordinal")
    return best, visible


WITNESS = ("record_index", "bacdive_id", "release_ordinal", "occurrence_id", "row_sha256",
           "locator_role", "locator_token_index", "locator_token", "locator_start_char",
           "locator_end_char")
MENTION = ("record_index", "bacdive_id", "pointer", "role", "raw_token", "normalized_doi",
           "start_char", "end_char", "reference_pointer", "reference_id", "raw_reference_id_json",
           *WITNESS[2:])


def verify(directory, phase, raw_path, release_member, scope_dir):
    manifest_bytes = (directory / "manifest.json").read_bytes()
    manifest = load_artifact_json(manifest_bytes)
    if manifest["locator_bridge_manifest_sha256"] not in PHASES["full"]["manifests"]:
        raise ValueError("Unaccepted locator bridge manifest")
    witness_sha = manifest["witnesses"]["sha256"]
    mention_sha = manifest["mentions"]["sha256"]
    witnesses = {}
    for row in parquet_rows(directory / "witnesses.parquet", witness_sha, WITNESS):
        if row["bacdive_id"] in witnesses:
            raise ValueError("Duplicate strain witness")
        witnesses[row["bacdive_id"]] = row

    def read_mentions():
        for row in parquet_rows(directory / "mentions.parquet", mention_sha, MENTION):
            saved = {k: row[k] for k in WITNESS}
            if witnesses.get(row["bacdive_id"]) != saved:
                raise ValueError("Mention does not reference its own strain's complete witness")
            yield row

    wanted, keys, counts = original_records(raw_path, phase, read_mentions())
    if {k: v["record_index"] for k, v in witnesses.items()} != wanted:
        raise ValueError("Strain witnesses do not exhaust the expected original records")
    best, visible = original_release(release_member, scope_dir, wanted,
                                     {r["release_ordinal"] for r in witnesses.values()})
    for strain, record in witnesses.items():
        _, ordinal, token_index, role, token, start, end = best[strain]
        row_digest, oid = visible[ordinal]
        values = (wanted[strain], strain, ordinal, oid, row_digest, role, token_index,
                  token, start, end)
        if any(record[k] != v for k, v in zip(WITNESS, values, strict=True)):
            raise ValueError("Selected release token, identity, rank or character span differs")
    expected = {
        "phase": phase, "doi_filter": PILOT_DOI if phase == "pilot" else None,
        "witnesses": {"rows": len(witnesses), "distinct_doi_keys": 0, "sha256": witness_sha,
                      "role_counts": dict(Counter(r["locator_role"] for r in witnesses.values()))},
        "mentions": {"rows": sum(counts.values()), "distinct_doi_keys": len(keys),
                     "sha256": mention_sha, "role_counts": dict(counts)},
        "witness_rule": "first subject, else first publications, else first object; lowest matching field token on that row",
        "release_manifest_sha256": RELEASE, "release_edge_member_sha256": MEMBER, "scope_sha256": SCOPE,
        "census_sha256": CENSUS, "raw_bacdive_sha256": RAW, "catalog_sha256": CATALOG,
        "catalog_readback_sha256": CATALOG_READBACK, "locator_bridge_sha256": PHASES["full"]["parquet"],
        "locator_bridge_manifest_sha256": manifest["locator_bridge_manifest_sha256"],
        "eligibility_join_sha256": "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24",
        "source_scope": "original typed DOI mentions with an explicit record-level released locator",
        "scientific_review_credit": 0, "production_credit": 0,
    }
    if not same_json(manifest, expected):
        raise ValueError("Bundle manifest differs from independent source and release readback")
    return {"verification": "passed", "phase": phase, "typed_mentions": sum(counts.values()),
            "typed_doi_keys": len(keys), "original_strains": len(wanted),
            "roles": dict(counts), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "release_edge_member_sha256": MEMBER, "raw_bacdive_sha256": RAW,
            "scientific_review_credit": 0, "production_credit": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("directory", "raw", "release-member", "scope", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--phase", choices=("pilot", "full"), required=True)
    args = parser.parse_args()
    result = encoded(verify(args.directory, args.phase, args.raw, args.release_member, args.scope))
    save_once(args.output, result)
    if args.output.read_bytes() != result:
        raise ValueError("Independent readback did not persist exactly")
    print(hashlib.sha256(result).hexdigest())
