"""Locate the primary BacDive originals outside the family maps in the 724 census.

Inputs: authenticated September partitions, the December 11 census, the 182
family matches and the case-level DOI exceptions. Output: private operator JSON
with physical predicates, evidence classes and previously verified DOI bindings.
"""

import argparse
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from kg_microbe_curation.identity import occurrence_id

EXACT = (
    "task102-census-233-20261211/handoff/exact-724.tsv",
    "af434612d17724cd409bcaa54861661f964c3280d3aac0cc1aa49aa35e5a7294",
)
MAPPED = (
    "bacdive-field-overlap-census-724-20261211/exact-182.tsv",
    "eef7850982b2983c6b5394aea0eb67e9f7354a5201f9d4c6b80d7a4d53627b5b",
)
CASES = (
    "authored-229-direct-field-text-20261211/outside-nine.tsv",
    "39f485a6559f5ca01fa68f8c2b59867bc477c8dfe9e538126b3d8f150beef650",
)
CENSUS = (
    "census-manifest.json",
    "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e",
)
PILOT = 3071896


def read_pinned(root, relative, digest):
    data = (root / relative).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Digest mismatch for {relative}")
    return data


def table(root, spec):
    return [line.split("\t") for line in read_pinned(root, *spec).decode().splitlines()]


def measure(root, census_dir, full):
    exact = {int(n): (oid, digest, role) for n, oid, digest, role in table(root, EXACT)}
    mapped = {int(n): (oid, digest, role) for n, oid, digest, role in table(root, MAPPED)}
    if (len(exact), len(mapped)) != (724, 182) or not mapped.items() <= exact.items():
        raise ValueError("Different source-map and review identities")

    cases = {}
    for n, oid, digest, family, field, parent, ref, literal, *_ in table(root, CASES):
        n = int(n)
        if n in mapped or n in cases or exact[n][:2] != (oid, digest):
            raise ValueError(f"Rebound, already mapped or duplicate case-level binding for {n}")
        cases[n] = dict(family=family, field=field, parent=parent, reference=ref, doi=literal)

    manifest = json.loads(read_pinned(census_dir, *CENSUS))
    source = manifest["source"]
    by_column = {name: index for index, name in enumerate(source["header"])}
    selection = sorted(exact) if full else [PILOT]
    primary_count = 0
    mapped_seen = set()
    checked = set()
    residuals = []
    for part in manifest["partitions"]:
        ordinals = [n for n in selection if part["first_row"] <= n <= part["last_row"]]
        if not ordinals:
            continue
        data = read_pinned(census_dir, part["path"], part["sha256"])
        rows = pq.read_table(
            pa.BufferReader(data),
            columns=["row_number", "occurrence_id", "row_sha256", "source_row"],
        )
        for n in ordinals:
            if n in checked:
                raise ValueError(f"Overlapping partitions at {n}")
            checked.add(n)
            row = rows.slice(n - part["first_row"], 1).to_pylist()[0]
            raw = row["source_row"]
            oid, digest, role = exact[n]
            recomputed = occurrence_id(
                manifest_sha256=source["manifest_sha256"],
                member=source["edge_member"],
                member_sha256=source["edge_member_sha256"],
                row_number=n,
                row_sha256=digest,
            )
            if (
                row["row_number"],
                row["occurrence_id"],
                row["row_sha256"],
                recomputed,
                hashlib.sha256(raw).hexdigest(),
            ) != (n, oid, digest, oid, digest):
                raise ValueError(f"Different physical identity at {n}")
            fields = raw.decode().rstrip("\r\n").split("\t")
            if fields[by_column["primary_knowledge_source"]] != "infores:bacdive":
                continue
            primary_count += 1
            if n in mapped:
                mapped_seen.add(n)
                continue
            residuals.append(
                dict(
                    ordinal=n,
                    occurrence_id=oid,
                    row_sha256=digest,
                    role=role,
                    predicate=fields[by_column["predicate"]],
                    binding_in_case_exception_table=cases.get(n),
                )
            )
    if checked != set(selection) or (full and mapped_seen != set(mapped)):
        raise ValueError("Incomplete physical join")
    if full and (primary_count, len(residuals)) != (256, 74):
        raise ValueError("Residual differs from the dated physical census")
    return dict(
        input_sha256={p: h for p, h in (EXACT, MAPPED, CASES, CENSUS)},
        physical_rows=len(checked),
        primary_bacdive=primary_count,
        family_map_matches=len(mapped_seen),
        residuals=residuals,
        by_predicate=Counter(r["predicate"] for r in residuals),
        by_review_class=Counter(r["role"] for r in residuals),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("root", "census", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--pilot", action="store_true")
    phase.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    pilot = measure(args.root, args.census, False)
    if len(pilot["residuals"]) != 1:
        raise ValueError("Pilot outside expected complement")
    result = pilot
    if args.verified_pilot:
        if json.loads(args.verified_pilot.read_bytes()) != pilot:
            raise ValueError("Saved pilot differs from replay")
        result = measure(args.root, args.census, True)
        if [r for r in result["residuals"] if r["ordinal"] == PILOT] != pilot["residuals"]:
            raise ValueError("Full result differs from pilot")
    with tempfile.NamedTemporaryFile(dir=args.out.parent, mode="w", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        os.link(stream.name, args.out)


if __name__ == "__main__":
    main()
