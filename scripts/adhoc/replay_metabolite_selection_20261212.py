"""Replay a small September BacDive metabolite selection. EdgeMech #224, 2026-12-12.

Selectors are headerless TSV (subject, predicate, object). A predicate-wide row uses
* in BOTH endpoint columns. Exact triples select every matching physical occurrence.
Inputs include the original member files and SHA256SUMS, owner JSONL and overlap
partitions, the fixed projection SQL, and the existing release-line verifier.
Use a one-original control first. Publish projection.tsv and checks.tsv in a new
directory only after both tools succeed. Eligibility remains a separate scope check.
"""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_files(manifest, expected, paths):
    if digest(manifest) != expected:
        raise ValueError("Input manifest digest mismatch")
    pins = {}
    for line in manifest.read_text().splitlines():
        value, name = line.split("  ", 1)
        key = (manifest.parent / name).resolve()
        if key in pins or not re.fullmatch("[0-9a-f]{64}", value):
            raise ValueError("Duplicate or malformed input pin")
        pins[key] = value
    for path in paths:
        if path.resolve() not in pins or digest(path) != pins[path.resolve()]:
            raise ValueError(f"Missing or incorrect input pin for {path}")
    return pins


def selections(path):
    rows = set()
    for line in path.read_text().splitlines():
        cells = tuple(line.split("\t"))
        if len(cells) != 3:
            raise ValueError("Expected three selector fields")
        subject, predicate, obj = cells
        if (subject == "*") != (obj == "*") or predicate == "*":
            raise ValueError("Use exact triples or two wildcard endpoints")
        if any(not re.fullmatch(r"[A-Za-z0-9_.:-]+", cell) for cell in cells if cell != "*"):
            raise ValueError("Invalid selector identifier")
        if cells in rows:
            raise ValueError("Duplicate selector")
        rows.add(cells)
    if not rows:
        raise ValueError("Empty selection")
    return rows


def rg(path, pattern, numbered=False):
    cmd = ["rg", "--no-config", "--color", "never", "--no-filename"]
    if numbered:
        cmd.append("--line-number")
    return subprocess.check_output([*cmd, "--", pattern, path])


def edge_pattern(rows):
    triples = [
        "\t".join(r"[^\t]+" if cell == "*" else re.escape(cell) for cell in row)
        for row in sorted(rows)
    ]
    return "^(?:" + "|".join(triples) + r")\t[^\t]*\tinfores:bacdive\t"


def quoted(value):
    return "'" + str(value).replace("'", "''") + "'"


def replay(args, out):
    release = args.release_manifest.parent
    edges, nodes = release / "merged-kg_edges.tsv", release / "merged-kg_nodes.tsv"
    pins = verify_files(
        args.pins,
        args.pins_sha256,
        [
            edges,
            nodes,
            args.release_manifest,
            args.producer,
            args.census,
            args.sql,
            args.verifier,
            args.native,
            args.owners,
            *args.partition,
        ],
    )
    rows = selections(args.selectors)
    pattern = edge_pattern(rows)
    with TemporaryDirectory(dir=out) as temporary:
        work = Path(temporary)
        physical = rg(edges, pattern, numbered=True)
        (work / "release").write_bytes(physical)
        (work / "producer").write_bytes(rg(args.producer, pattern, numbered=True))
        originals = {}
        for line in physical.splitlines():
            number, raw = line.split(b":", 1)
            originals[int(number) - 1] = tuple(raw.decode().split("\t")[:3])
        observed = set(originals.values())
        predicates = {row[1] for row in observed}
        if len(originals) != args.expected or any(
            (p not in predicates if s == "*" else (s, p, o) not in observed) for s, p, o in rows
        ):
            raise ValueError("Physical population or requested selector differs")
        if args.ordinal is not None and set(originals) != {args.ordinal}:
            raise ValueError("Pilot identity differs")
        identifiers = {v for row in observed for v in row}
        labels = rg(nodes, "^(?:" + "|".join(map(re.escape, sorted(identifiers))) + r")\t")
        with (work / "labels").open("wb") as stream:
            for line in labels.splitlines():
                cells = line.split(b"\t")
                stream.write(cells[0] + b"\t" + cells[2] + b"\n")
        with gzip.open(args.owners, "rb") as owners, (work / "owners.jsonl").open("wb") as selected:
            for line in owners:
                if json.loads(line)["ordinal"] in originals:
                    selected.write(line)
        partitions = ", ".join(quoted(path.resolve()) for path in args.partition)
        setup = f"""
SET threads=1;
CREATE VIEW physical AS SELECT * FROM read_parquet([{partitions}]);
CREATE VIEW native AS SELECT * FROM read_json_objects({quoted(args.native.resolve())},format='array');
CREATE VIEW owners AS SELECT * FROM read_json_auto({quoted(work / "owners.jsonl")});
CREATE VIEW labels AS SELECT * FROM read_csv({quoted(work / "labels")},delim='\t',header=false,
    quote='', escape='', columns={{'id':'VARCHAR','name':'VARCHAR'}});
CREATE VIEW expected AS SELECT {args.expected} AS n;
"""
        with (out / "projection.tsv").open("wb") as projection:
            subprocess.run(
                ["duckdb", "-batch", "-bail", "-csv", "-header", "-separator", "\t"],
                input=(setup + args.sql.read_text()).encode(),
                stdout=projection,
                check=True,
            )
        cmd = [
            sys.executable,
            args.verifier,
            "--projection",
            out / "projection.tsv",
            "--physical",
            work / "release",
            "--producer",
            work / "producer",
            "--release-manifest",
            args.release_manifest,
            "--census",
            args.census,
            "--census-sha256",
            pins[args.census.resolve()],
            "--expected-originals",
            str(args.expected),
        ]
        for predicate in sorted(predicates):
            cmd.extend(["--predicate", predicate])
        if args.ordinal is not None:
            cmd.extend(["--ordinal", str(args.ordinal)])
        with (out / "checks.tsv").open("wb") as checks:
            subprocess.run(cmd, check=True, stdout=checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "selectors",
        "pins",
        "release-manifest",
        "producer",
        "native",
        "owners",
        "census",
        "sql",
        "verifier",
        "output",
    ):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--partition", required=True, action="append", type=Path)
    parser.add_argument("--pins-sha256", required=True)
    parser.add_argument("--expected", type=int, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    if args.output.exists() or args.expected < 1:
        parser.error("Use a new output path and a positive expected population")
    with TemporaryDirectory(dir=args.output.parent) as staging:
        out = Path(staging).resolve() / "result"
        out.mkdir(mode=0o700)
        replay(args, out)
        out.rename(args.output)


if __name__ == "__main__":
    main()
