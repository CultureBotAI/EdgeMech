"""Trace the historical candidate IDs absent from the merged release, 2026-12-09.

Read the canonical 116/120/357-row wave bundles, their private SQLite projections,
the retained transform cohorts and the original release TSV. Emit a private
receipt of exact projection aliases or transform triple multiplicities.
"""

import argparse
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from verify_historical_quote_release_20261209 import (
    CANDIDATES_SHA,
    MEMBER_SHA,
    SOURCE_SHA,
    pinned,
    require,
)

WAVES = {
    116: ("review-campaign-20261109/consolidated-v2", "57615a7b0e716720170d4972c4042bbdec04dd812596639921f3d7adba6c8514"),
    120: ("review-campaign-wave3-incompatible-scope-20261109/consolidated-wave3",
          "4f9f657691fb9d732c4deacb61bf291ce1061f4f23dd8e668b23d818279fabbf"),
    357: ("review-campaign-wave4-all-cohorts-20261109/consolidated-wave4",
          "866593136f5cbe6889252a64df155e5764313bffd1b824fe475f33fa756866ba"),
}
SAMPLES = {
    "edge-sample-review-20261112": "e4addcfec2703cf8ef2cf879d5d1c244f5eefbd0cde0096b5e7f7170e06c8641",
    "edge-recanary-20261113": "76b4556e9bb62cde92eaed764710f8bbe4a420b016602be1945cb9ed3d53d703",
}
FIXTURE = "urn:kg-microbe:occurrence:v1:" + "1" * 64


def waves(workspace):
    aliases = {}
    originals = {}
    for n, (name, digest) in WAVES.items():
        root = workspace / name
        receipt = json.loads(pinned(root / "campaign-verification-receipt.json", digest))
        docs = {}
        for key, label in (("authoritative_full", "authoritative-full-snapshot"),
                           ("storage_projection", "storage-projection")):
            doc = json.loads(pinned(root / f"{label}-bundle-{n}.json", receipt[key + "_bundle_sha256"]))
            docs[key] = {r["occurrence_id"] for r in doc["decisions"]}
            require(len(docs[key]) == n, "Nonunique historical bundle identities")
        originals[n] = docs["authoritative_full"]
        path = root / f"consolidated-ledger-{n}.sqlite"
        # Each ledger is under 4 MiB. Query the verified byte image without reopening its source path.
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(pinned(path, receipt["consolidated_ledger_sha256"]))
            db.execute("PRAGMA query_only=ON")
            rows = db.execute("SELECT occurrence_id, row_number, row_sha256, source_row FROM occurrences")
            local = set()
            for oid, number, row_hash, source_row in rows:
                raw = source_row.encode("utf-8")
                require(hashlib.sha256(raw).hexdigest() == row_hash and oid not in aliases, "Projection row mismatch")
                aliases[oid] = (raw, n, number, row_hash)
                local.add(oid)
            require(local == docs["storage_projection"], "SQLite and projection bundle identities differ")
    return aliases, originals


def transform_rows(repo):
    result = {}
    for name, digest in SAMPLES.items():
        for line in pinned(repo / "artifacts" / name / "canary.jsonl", digest).splitlines():
            row = json.loads(line)
            oid = row["occurrence_id"]
            require(oid not in result, "Duplicate transform occurrence ID")
            # XMechBay materialize_m5_non_ontology_edges_and_doi_cache_20261109.py:199.
            # Its local row_number() is over rows surviving the ontology-key anti-join.
            # The window has no ORDER BY and does not identify a physical TSV position.
            suffix = "\t".join(row[key] for key in ("subject", "predicate", "object", "primary_knowledge_source"))
            identity = f"{row['origin_transform']}:{row['transform_row_number']}:{suffix}"
            require("urn:kg-microbe:occurrence:v1:" + hashlib.sha256(identity.encode()).hexdigest() == oid,
                    "Historical transform identity cannot be reproduced")
            triple = tuple(row[key].encode() for key in ("subject", "predicate", "object"))
            result[oid] = (triple, row["row_number"], row["transform_row_number"], row["origin_transform"])
    return result


def scan_release(path, count, on_row):
    digest = hashlib.sha256()
    rows = 0
    with path.open("rb") as stream:
        raw_header = stream.readline()
        digest.update(raw_header)
        header = raw_header.removesuffix(b"\n").removesuffix(b"\r").split(b"\t")
        fields = (b"subject", b"predicate", b"object")
        require(all(header.count(name) == 1 for name in fields), "Invalid release header")
        indices = tuple(header.index(name) for name in fields)
        for rows, raw in enumerate(stream, 1):
            digest.update(raw)
            values = raw.removesuffix(b"\n").removesuffix(b"\r").split(b"\t")
            require(len(values) == len(header), "Wrong release row width")
            on_row(rows, raw, tuple(values[i] for i in indices))
    require(digest.hexdigest() == MEMBER_SHA and rows == count, "Release member digest or count differs")


def trace_projections(aliases, originals, member, count, phase):
    selected = sorted(aliases)[:1] if phase == "canary" else sorted(aliases)
    sources = defaultdict(list)
    matches = defaultdict(list)
    same_projection = Counter((row[1], row[0]) for row in aliases.values())
    for projected in selected:
        sources[aliases[projected][0]].append(projected)

    def visit(number, line, triple):
        for projected in sources.get(line, ()):
            _, wave, _, row_hash = aliases[projected]
            candidate = occurrence_id(manifest_sha256=SOURCE_SHA, member=member.name, member_sha256=MEMBER_SHA,
                                      row_number=number, row_sha256=row_hash)
            if candidate in originals[wave]:
                matches[projected].append((candidate, number))

    scan_release(member, count, visit)
    return [{"projection_id": oid, "projection_row_number": aliases[oid][2], "wave_size": aliases[oid][1],
             "row_sha256": aliases[oid][3], "release_candidates":
             [{"occurrence_id": ident, "row_number": number} for ident, number in matches[oid]],
             "classification": "unique_exact_row_and_authoritative_wave"
             if len(matches[oid]) == 1 and same_projection[(aliases[oid][1], aliases[oid][0])] == 1 else
             "ambiguous" if matches[oid] else "no_byte_identical_authoritative_row"} for oid in selected]


def trace_transforms(transforms, member, count, phase):
    selected = list(transforms)[:1] if phase == "canary" else list(transforms)
    triples = defaultdict(list)
    for oid in selected:
        triples[transforms[oid][0]].append(oid)
    counts = Counter()
    positions = {}
    locators = defaultdict(list)
    for oid in selected:
        _, global_number, local_number, _ = transforms[oid]
        locators[global_number].append((oid, "global"))
        locators[local_number].append((oid, "transform"))

    def visit(number, line, triple):
        counts.update(triples.get(triple, ()))
        for oid, name in locators.get(number, ()):
            positions[oid, name] = transforms[oid][0] == triple

    scan_release(member, count, visit)
    return [{"transform_id": oid, "origin": transforms[oid][3], "global_number": transforms[oid][1],
             "transform_number": transforms[oid][2], "same_triple_release_rows": counts[oid],
             "triple_matches_at_global_number": positions.get((oid, "global"), False),
             "triple_matches_at_transform_number": positions.get((oid, "transform"), False),
             "classification": "transform_lineage_only"} for oid in selected]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "release", "candidates", "repo"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--kind", choices=("projections", "transforms"), required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    descriptors = json.loads(pinned(args.release / "manifest.json", SOURCE_SHA))["members"]
    member = args.release / "merged-kg_edges.tsv"
    descriptor = descriptors[member.name]
    require(descriptor["sha256"] == MEMBER_SHA, "Different release member")
    aliases, originals = waves(args.workspace)
    transforms = transform_rows(args.repo)
    old = set(json.loads(pinned(args.candidates, CANDIDATES_SHA))["candidate_union_ids"])
    groups = [set(aliases), set.union(*originals.values()), set(transforms), {FIXTURE}]
    require(list(map(len, groups)) == [593, 593, 100, 1] and len(old) == 1287 and set.union(*groups) == old,
            "Candidate universe or dispositions changed")
    if args.kind == "projections":
        links = trace_projections(aliases, originals, member, descriptor["rows"], args.phase)
    else:
        links = trace_transforms(transforms, member, descriptor["rows"], args.phase)
    print(json.dumps({"phase": args.phase, "kind": args.kind, "raw_member_sha256": MEMBER_SHA,
                      "candidate_ledger_sha256": CANDIDATES_SHA, "source_manifest_sha256": SOURCE_SHA,
                      "wave_receipts_sha256": {n: values[1] for n, values in WAVES.items()},
                      "sample_sha256": SAMPLES,
                      "historical_transform_ids_reproduced": len(transforms),
                      "transform_local_number_scope": "unordered window over retained transform join rows",
                      "rows": links, "fixture_id": FIXTURE, "production_credit": 0},
                     sort_keys=True))


if __name__ == "__main__":
    main()
