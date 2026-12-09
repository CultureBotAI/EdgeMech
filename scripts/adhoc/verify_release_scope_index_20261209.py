"""Verify private EdgeMech ordinal flags against the original release stream (2026-12-09).

For the post-PR299 review scope. Read ontology TSVs as literal bytes, walk
merged release rows sequentially, and compare every expected ordinal flag with
its saved shard. Historical membership comes from pinned census UUID columns.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from kg_microbe_curation.identity import occurrence_id

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
AUTHORITY = "667070867f17dec5b1e3d1d4394dc99409e1b315d9bc4379fc2dbd69d053f908"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
CANDIDATES = "32522e9a12210217a15cbf17e6ef1be75234140480d010701a5abf7229cd56be"
QUOTES = "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def hashed_bytes(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"Digest mismatch: {path.name}")
    return data


def authority_keys(kg, acceptance):
    keys, names = set(), set()
    for name, descriptor in acceptance["admitted_ontology_edge_files"].items():
        with (kg / name).open("rb") as stream:
            header = stream.readline()
            digest = hashlib.sha256(header)
            fields = header.rstrip(b"\r\n").split(b"\t")
            positions = [fields.index(x) for x in (b"subject", b"predicate", b"object", b"primary_knowledge_source")]
            for line in stream:
                digest.update(line)
                row = line.rstrip(b"\r\n").split(b"\t")
                key = tuple(row[i] for i in positions)
                keys.add(b"\t".join(key))
                names.add(key[-1])
        require(digest.hexdigest() == descriptor["sha256"], f"Ontology transform digest mismatch: {name}")
    return keys, names


def checked_flags(args):
    index = json.loads(hashed_bytes(args.index / "manifest.json", args.manifest_sha256))
    census = json.loads(hashed_bytes(args.census / "census-manifest.json", CENSUS))
    acceptance = json.loads(hashed_bytes(args.authority, AUTHORITY))
    ledger = json.loads(hashed_bytes(args.candidates, CANDIDATES))["candidate_union_ids"]
    quotes = json.loads(hashed_bytes(args.quotes, QUOTES))["exact_release_links"]
    quote_rows = {q["row_number"]: q["occurrence_id"] for q in quotes}
    expected_bindings = dict(census_manifest_sha256=CENSUS, authority_sha256=AUTHORITY, member_sha256=MEMBER,
                             release_manifest_sha256=RELEASE, candidate_ledger_sha256=CANDIDATES,
                             historical_quote_sha256=QUOTES)
    require(all(index.get(k) == v for k, v in expected_bindings.items()), "Index provenance mismatch")
    require(index["source_files"] == acceptance["admitted_ontology_edge_files"], "Ontology inputs differ")
    require(index["phase"] in ("full", "first_partition"), "Unknown index extent")
    full = index["phase"] == "full"
    parts = census["partitions"] if full else census["partitions"][:1]
    require(len(index["partitions"]) == len(parts), "Incomplete proof partitions")
    keys, names = authority_keys(args.kg, acceptance)
    historical_ids = pa.array(ledger)
    release_desc = json.loads(hashed_bytes(args.release / "manifest.json", RELEASE))
    require(release_desc["members"]["merged-kg_edges.tsv"]["sha256"] == MEMBER, "Wrong release member")
    populations = Counter()
    raw_digest = hashlib.sha256()
    mask_digest = hashlib.sha256()
    n = 0
    with (args.release / "merged-kg_edges.tsv").open("rb") as stream:
        header = stream.readline()
        require(header == bytes.fromhex(census["source"]["header_hex"]), "Incorrect release header")
        raw_digest.update(header)
        for i, (descriptor, part) in enumerate(zip(index["partitions"], parts, strict=True)):
            require(descriptor["index"] == i and descriptor["first"] == n + 1 == part["first_row"]
                    and descriptor["last"] == part["last_row"] and descriptor["census_partition_sha256"] == part["sha256"],
                    "Shard input bounds mismatch")
            block = zlib.decompress(hashed_bytes(args.index / descriptor["file"], descriptor["sha256"]))
            require(len(block) == part["rows"] and hashlib.sha256(block).hexdigest() == descriptor["uncompressed_sha256"],
                    "Wrong decoded ordinal shard")
            columns = ["row_number", "occurrence_id"] if full else ["row_number", "occurrence_id", "row_sha256"]
            p = pq.read_table(pa.BufferReader(hashed_bytes(args.census / part["path"], part["sha256"])), columns=columns)
            require(p.column("row_number").to_pylist() == list(range(part["first_row"], part["last_row"] + 1)),
                    "Census ordinals are not contiguous")
            historical = pc.cast(pc.is_in(p.column("occurrence_id"), value_set=historical_ids), pa.uint8())
            historical = historical.combine_chunks().to_numpy().tobytes()
            for j, saved in enumerate(block):
                n += 1
                line = stream.readline()
                raw_digest.update(line)
                fields = line.split(b"\t", 5)
                require(len(fields) == 6, f"Missing or malformed released row {n}")
                if not full:
                    require(hashlib.sha256(line).hexdigest() == p.column("row_sha256")[j].as_py(),
                            f"Real release prefix differs from pinned census at {n}")
                subj, pred, obj, _, source = fields[:5]
                matched = b"\t".join((subj, pred, obj, source)) in keys
                label = 0
                if matched:
                    label = 1 if pred == b"biolink:subclass_of" else 2 if pred in (b"biolink:part_of", b"biolink:has_part") else 3
                expected = label + historical[j] * 4 + (n in quote_rows) * 8 + (source in names) * 16
                require(expected == saved, f"Saved ordinal membership mismatch at {n}")
                if expected & 12:
                    derived = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                                            row_number=n, row_sha256=hashlib.sha256(line).hexdigest())
                    require(derived == p.column("occurrence_id")[j].as_py()
                            and (n not in quote_rows or derived == quote_rows[n]), "Historical occurrence ID mismatch")
            populations.update(block)
            mask_digest.update(block)
        if full:
            require(stream.read(1) == b"" and n == 17_637_435 and raw_digest.hexdigest() == MEMBER,
                    "Incomplete release or wrong bytes")
    require(n == index["occurrences"] and dict(populations) == {int(k): v for k, v in index["populations"].items()},
            "Manifest totals differ from independent replay")
    totals = [sum(v for flag, v in populations.items() if flag & 3 == category) for category in range(4)]
    prior = sum(v for k, v in populations.items() if k & 4)
    quote = sum(v for k, v in populations.items() if k & 8)
    if full:
        require(totals == [16_044_752, 1_401_323, 35_013, 156_347] and prior == 593 and quote == 10,
                "Published release or historical strata disagree")
    return dict(index_manifest_sha256=args.manifest_sha256, phase=index["phase"], checked_occurrences=n,
                checked_partitions=len(parts), verified_original_member_in_full=full, source_stream_digest=raw_digest.hexdigest(),
                uncompressed_index_sha256=mask_digest.hexdigest(), counts_in_class_order=totals,
                candidate_ledger_members=prior, ten_quote_pilot_members=quote,
                both_historical_flags=sum(v for k, v in populations.items() if k & 12 == 12), independent_replay_passed=True,
                scientific_review_credit=0, exclusion_policy_selected=False, baseline_frozen=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "release", "census", "authority", "candidates", "quotes", "index", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    options = parser.parse_args()
    result = checked_flags(options)
    with options.receipt.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write("\n")
    require(json.loads(options.receipt.read_bytes()) == result, "Independent verifier receipt readback failed")
    print(options.receipt, hashlib.sha256(options.receipt.read_bytes()).hexdigest(), result["checked_occurrences"])
