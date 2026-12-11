"""Measure eligible September source/predicate populations against a saved census, 2026-12-11.

Inputs: the frozen release, eligibility shards and Task94 census or a pinned successor index.
Output: a private aggregate for one pilot shard or the complete released member.
"""

import argparse
import hashlib
import json
import zlib
from collections import Counter
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id
from nonblind_six_axis_coverage_20261209 import MANIFEST, MEMBER, MEMBER_SHA, SCOPE, pinned, require
from reconcile_native_authored_coverage_20261210 import publish

CENSUS_SHA = "611522c96f4656f2fd42700f19702bbb547e5704b3c65f6263bde4b66a6e3b4b"
PILOT_INDEX = 0


def measure_partition(stream, member_hash, partition, scope_dir, enrolled):
    bits = zlib.decompress(pinned(scope_dir / partition["file"], partition["sha256"]))
    first, last = partition["first"], partition["last"]
    require(len(bits) == (last - first + 8) // 8, "Unexpected bitmap size")
    require(hashlib.sha256(bits).hexdigest() == partition["bitmap_sha256"], "Wrong bitmap")
    populations = Counter()
    reviews = Counter()
    for offset, ordinal in enumerate(range(first, last + 1)):
        raw = next(stream)
        member_hash.update(raw)
        if not bits[offset // 8] & (1 << (offset % 8)):
            require(ordinal not in enrolled, "Census original excluded by release scope")
            continue
        _, predicate, _, _, source, _ = raw.split(b"\t", 5)
        pair = source, predicate
        populations[pair] += 1
        if ordinal in enrolled:
            row = enrolled[ordinal]
            digest = hashlib.sha256(raw).hexdigest()
            ident = occurrence_id(
                manifest_sha256=MANIFEST,
                member=MEMBER,
                member_sha256=MEMBER_SHA,
                row_number=ordinal,
                row_sha256=digest,
            )
            require(
                (digest, ident, source.decode())
                == (row["row_sha256"], row["occurrence_id"], row["primary_knowledge_source"]),
                "Physical identity or source differs from census",
            )
            reviews[pair, row["role"]] += 1
    require(populations.total() == partition["eligible"], "Shard eligibility count differs")
    return populations, reviews


def table(populations, reviews):
    rows = []
    for pair, eligible in sorted(populations.items()):
        overlap = reviews[pair, "authored_and_historical"]
        authored = reviews[pair, "authored"] + overlap
        historical = reviews[pair, "historical_only"] + overlap
        public_only = reviews[pair, "reported_only"]
        documented = authored + historical - overlap + public_only
        rows.append(
            dict(
                source=pair[0].decode(),
                predicate=pair[1].decode(),
                eligible=eligible,
                authored=authored,
                historical=historical,
                authored_and_historical=overlap,
                public_report_only=public_only,
                documented_or_reported=documented,
                outside_documented_or_reported=eligible - documented,
            )
        )
    return rows


def enrollment(path, index_sha256):
    digest = CENSUS_SHA if index_sha256 is None else index_sha256
    document = json.loads(pinned(path, digest))
    rows = document["rows"] if index_sha256 is None else document["originals"]
    require(
        all(type(row["ordinal"]) is int and row["ordinal"] > 0 for row in rows),
        "Expected a positive integer ordinal",
    )
    enrolled = {row["ordinal"]: row for row in rows}
    require(enrolled and len(enrolled) == len(rows), "Missing or duplicate enrollment")
    if index_sha256 is not None:
        additions = list(document.get("additions", []))
        if "addition" in document:
            additions.append(document["addition"])
        for addition in additions:
            entry = addition["entry"]
            ordinal = entry["ordinal"]
            require(
                type(ordinal) is int and entry == enrolled.get(ordinal),
                "Addition differs from census enrollment",
            )
        enrolled = {n: dict(row, role=row["census_role"]) for n, row in enrolled.items()}
    roles = {"authored", "authored_and_historical", "historical_only", "reported_only"}
    require(all(row["role"] in roles for row in enrolled.values()), "Unknown census role")
    return enrolled, document


def run(release_dir, scope_dir, census_path, pilot_path, index_sha256=None):
    manifest = json.loads(pinned(release_dir / "manifest.json", MANIFEST))
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    enrolled, census = enrollment(census_path, index_sha256)
    require(manifest["members"][MEMBER]["sha256"] == MEMBER_SHA, "Unexpected release")
    populations, reviews = Counter(), Counter()
    member_hash = hashlib.sha256()
    pilot = None
    next_ordinal = 1
    with (release_dir / MEMBER).open("rb") as stream:
        header = next(stream)
        member_hash.update(header)
        require(
            header.split(b"\t")[:5]
            == [
                b"subject",
                b"predicate",
                b"object",
                b"relation",
                b"primary_knowledge_source",
            ],
            "Unexpected release columns",
        )
        for partition in scope["partitions"]:
            require(partition["first"] == next_ordinal, "Discontinuous scope")
            next_ordinal = partition["last"] + 1
            counts, roles = measure_partition(stream, member_hash, partition, scope_dir, enrolled)
            populations.update(counts)
            reviews.update(roles)
            if partition["index"] == PILOT_INDEX:
                pilot = dict(
                    phase="pilot",
                    partition=PILOT_INDEX,
                    groups=table(counts, roles),
                    release_sha256=MEMBER_SHA,
                    scope_sha256=SCOPE,
                    census_sha256=index_sha256 or CENSUS_SHA,
                )
                if pilot_path is None:
                    # Authenticate the pilot against the complete physical release.
                    for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                        member_hash.update(chunk)
                    break
                require(json.loads(pilot_path.read_bytes()) == pilot, "Saved pilot differs")
        else:
            require(not stream.read(1), "Rows after last scope shard")
    require(member_hash.hexdigest() == MEMBER_SHA, "Release member digest differs")
    if pilot_path is None:
        return pilot
    groups = table(populations, reviews)
    totals = {
        field: sum(row[field] for row in groups)
        for field in (
            "authored", "authored_and_historical", "documented_or_reported", "eligible",
            "historical", "outside_documented_or_reported", "public_report_only",
        )
    }
    if index_sha256 is None:
        for source, expected in census["sources"].items():
            matching = [r for r in groups if r["source"] == source]
            for field, value in expected.items():
                require(sum(r[field] for r in matching) == value, f"{source} {field} differs")
        require(totals == census["totals"], "Census totals differ")
    require(next_ordinal == manifest["members"][MEMBER]["rows"] + 1, "Physical row count differs")
    require(
        populations.total() == scope["eligible"] and reviews.total() == len(enrolled),
        "Incomplete coverage",
    )
    return dict(
        phase="full",
        groups=groups,
        totals=totals,
        release_sha256=MEMBER_SHA,
        scope_sha256=SCOPE,
        census_sha256=index_sha256 or CENSUS_SHA,
        added_reviews=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("release", "scope", "census", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--index-sha256", help="Use this pinned citation index as the census")
    phases = parser.add_mutually_exclusive_group(required=True)
    phases.add_argument("--pilot", action="store_true")
    phases.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    result = run(args.release, args.scope, args.census, args.verified_pilot, args.index_sha256)
    publish(args.out, result)


if __name__ == "__main__":
    main()
