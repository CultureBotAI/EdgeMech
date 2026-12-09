"""Compare one November LPSN projection with a retained producer for EdgeMech #220.

2026-12-09. Inputs are the hash-pinned phase-one Parquet, the finalized LPSN TSV
and its producer receipt. Print a private JSON diagnostic. The caller reserves
the output and reopens it. No paper, scientific assessment or credit is produced.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

FIELDS = (
    "subject",
    "predicate",
    "object",
    "relation",
    "primary_knowledge_source",
    "knowledge_level",
    "agent_type",
    "publications",
)
PINS = {
    "projection": "ae66dcd4e3d5c3e19eb8b66951aae7da7b54b717b32324bd2c5963f3cffc4a74",
    "producer": "c5e39f276cc32b260bb11f35afbc14a40fa85b0d217e047a1b7bc2ac5f496c03",
    "finalizer": "17960f9c53eed0bfa896c2cecbdc9714cab4480511f9f2089b7a5dce5aefe82b",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_pin(path, expected):
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    require(digest == expected, f"Unexpected file digest for {path.name}")


def literal(text):
    return "'" + str(text).replace("'", "''") + "'"


def projection_rows(cli, path, selector):
    filter_sql = "" if selector is None else " AND occurrence_id = " + literal(selector)
    columns = ", ".join(FIELDS)
    query = (
        "SET threads = 1; SELECT to_json(struct_pack("
        "ordinal := transform_row_number, global_ordinal := global_row_number, "
        f"id := occurrence_id, fields := list_value({columns}))) "
        f"FROM read_parquet({literal(path)}) WHERE origin_transform = 'lpsn/edges.tsv'"
        f"{filter_sql}"
    )
    result = subprocess.run(
        [str(cli), "-batch", "-noheader", "-list", ":memory:", "-c", query],
        check=True,
        stdout=subprocess.PIPE,
    )
    for line in result.stdout.splitlines():
        yield json.loads(line)


def compare(args):
    # Each parser opens only a private verified copy, including both DuckDB calls.
    with tempfile.TemporaryDirectory(prefix="lpsn-projection-") as temporary:
        root = Path(temporary)
        for name, pin in PINS.items():
            source = getattr(args, name).resolve(strict=True)
            destination = root / name
            if sys.platform == "darwin":
                subprocess.run(["/bin/cp", "-c", source, destination], check=True)
            else:
                shutil.copyfile(source, destination)
            destination.chmod(0o400)
            file_pin(destination, pin)
        return compare_snapshot(root, args)


def compare_snapshot(root, args):
    final = json.loads((root / "finalizer").read_bytes())
    require(final["tsv_quoting"] == "none", "Unexpected source TSV quoting")
    require(final["members"]["edges.tsv"]["sha256"] == PINS["producer"], "Wrong finalizer member")
    selected = list(projection_rows(args.duckdb, root / "projection", args.occurrence))
    require(len(selected) == 1, "Expected exactly one selected original in the LPSN projection")
    target = selected[0]
    assertion = tuple(target["fields"])
    produced = Counter()
    matched_rows = []
    ordinal_witness = None
    with (root / "producer").open("rb") as source:
        header = next(source).decode().rstrip("\r\n").split("\t")
        require(tuple(header) == FIELDS, "Unexpected producer header or field order")
        for ordinal, line in enumerate(source, 1):
            fields = tuple(line.decode().rstrip("\r\n").split("\t"))
            require(len(fields) == len(FIELDS), "Malformed physical producer row")
            if args.full:
                produced[fields] += 1
            if fields == assertion:
                matched_rows.append({"ordinal": ordinal, "row_sha256": sha(line)})
            if ordinal == target["ordinal"]:
                ordinal_witness = {"fields": fields, "row_sha256": sha(line)}
    require(ordinal_witness is not None, "Projection ordinal outside physical source")
    result = {
        "source_sha256": PINS,
        "fields": FIELDS,
        "phase": "all_lpsn_rows" if args.full else "single_selected_occurrence",
        "selected": target,
        "physical_matches": matched_rows,
        "physical_row_at_projection_ordinal": ordinal_witness,
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }
    if args.full:
        projected = Counter()
        seen_ids = set()
        seen_ordinals = set()
        for row in projection_rows(args.duckdb, root / "projection", None):
            projected[tuple(row["fields"])] += 1
            seen_ids.add(row["id"])
            seen_ordinals.add(row["ordinal"])
        require(len(seen_ids) == len(seen_ordinals) == projected.total(), "Repeated ID or ordinal")
        require(seen_ordinals == set(range(1, projected.total() + 1)), "Noncontiguous ordinals")
        result["comparison"] = {
            "physical_rows": produced.total(),
            "projection_rows": projected.total(),
            "physical_distinct_field_tuples": len(produced),
            "projection_distinct_field_tuples": len(projected),
            "physical_only_with_multiplicity": (produced - projected).total(),
            "projection_only_with_multiplicity": (projected - produced).total(),
            "selected_tuple_multiplicity_in_projection": projected[assertion],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (*PINS, "duckdb"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--occurrence", required=True)
    parser.add_argument("--full", action="store_true")
    print(json.dumps(compare(parser.parse_args()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
