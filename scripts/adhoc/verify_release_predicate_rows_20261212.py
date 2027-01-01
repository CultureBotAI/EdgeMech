"""Verify numbered release/producer extracts against projected originals and a dated census.

EdgeMech #224, 2026-12-12. Inputs are the project_release_metabolite_reference TSV,
two unmodified rg -n extracts of individual TSV members, the KG release manifest,
and the headerless four-column census (ordinal, occurrence ID, row SHA-256, role).
Write one TSV line per original/producer binding to stdout after all checks succeed.
Run a pilot with one projected ordinal and exactly its physical and producer lines.
Coverage is relative to the supplied extracts and independently expected population.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

MEMBER = "merged-kg_edges.tsv"
BINDING = ("subject", "predicate", "object", "primary_knowledge_source", "release_publications")
# Indices of the thirteen finalized BacDive producer columns within the merged edge layout.
RELEASE_SHARED = (0, 1, 2, 3, 4, 5, 6, 9, 12, 13, 21, 27, 28)
OUTPUT = (
    "ordinal", "occurrence_id", "row_sha256", "release_line", "release_line_sha256",
    "producer_line", "producer_line_sha256", "prior_census",
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def positive(text):
    if not re.fullmatch(r"[1-9][0-9]*", text):
        raise ValueError(f"Invalid positive integer: {text!r}")
    return int(text)


def numbered_rows(path, width, columns):
    rows = {}
    with path.open("rb") as stream:
        for line in stream:
            prefix, separator, raw = line.partition(b":")
            if not separator or not raw.endswith(b"\n") or raw.endswith(b"\r\n"):
                raise ValueError(f"Expected a numbered LF-terminated row in {path.name}")
            number = positive(prefix.decode("ascii"))
            fields = raw[:-1].decode("utf-8").split("\t")
            if number < 2 or number in rows or len(fields) != width:
                raise ValueError(f"Invalid or duplicate {path.name} line {number}")
            rows[number] = sha256(raw), tuple(fields[i] for i in columns)
    return rows


def census_roles(path, expected_sha, identity):
    data = path.read_bytes()
    if sha256(data) != expected_sha:
        raise ValueError("Census digest mismatch")
    roles = {}
    for fields in csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t",
                             quoting=csv.QUOTE_NONE):
        if len(fields) != 4:
            raise ValueError("Expected four census fields")
        ordinal_text, identifier, digest, role = fields
        ordinal = positive(ordinal_text)
        if ordinal in roles or identifier != identity(ordinal, digest) or not role.strip():
            raise ValueError(f"Invalid or duplicate census identity or role at {ordinal}")
        roles[ordinal] = identifier, digest, role
    return roles


def verify(args):
    manifest = args.release_manifest.read_bytes()
    member = json.loads(manifest)["members"][MEMBER]
    manifest_sha = sha256(manifest)

    def identity(ordinal, digest):
        if not 1 <= ordinal <= member["rows"]:
            raise ValueError(f"Ordinal outside release: {ordinal}")
        return occurrence_id(manifest_sha256=manifest_sha, member=MEMBER,
                             member_sha256=member["sha256"], row_number=ordinal, row_sha256=digest)

    census = census_roles(args.census, args.census_sha256, identity)
    physical = numbered_rows(args.physical, 30, RELEASE_SHARED)
    producers = numbered_rows(args.producer, 13, range(13))
    producer_lines = defaultdict(set)
    for number, (_, cells) in producers.items():
        producer_lines[cells].add(number)
    seen_ordinals = set()
    used_producers = set()
    results = []
    with args.projection.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", strict=True)
        required = set(BINDING) | {"ordinal", "occurrence_id", "row_sha256", "admitted_producer_lines"}
        header = reader.fieldnames or []
        if not required.issubset(header) or len(header) != len(set(header)):
            raise ValueError("Missing or duplicate projection columns")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Projection row width differs from its header")
            ordinal = positive(row["ordinal"])
            if ordinal in seen_ordinals or (args.ordinal is not None and ordinal != args.ordinal):
                raise ValueError(f"Unexpected or duplicate projected ordinal {ordinal}")
            seen_ordinals.add(ordinal)
            identifier, digest = row["occurrence_id"], row["row_sha256"]
            if identifier != identity(ordinal, digest):
                raise ValueError(f"Occurrence ID mismatch at {ordinal}")
            binding = tuple(row[key] for key in BINDING)
            if row["predicate"] not in args.predicate or row["primary_knowledge_source"] != args.source:
                raise ValueError(f"Unexpected source or predicate at {ordinal}")
            actual = physical.get(ordinal + 1)
            if actual is None or actual[0] != digest:
                raise ValueError(f"Physical row mismatch at {ordinal}")
            cells = actual[1]
            if tuple(cells[i] for i in (0, 1, 2, 4, 10)) != binding:
                raise ValueError(f"Projected fields differ from physical row at {ordinal}")
            role = f"outside_dated_{len(census)}"
            if ordinal in census:
                census_id, census_digest, role = census[ordinal]
                if (identifier, digest) != (census_id, census_digest):
                    raise ValueError(f"Conflicting census triple at {ordinal}")
            pairs = json.loads(row["admitted_producer_lines"])
            if not isinstance(pairs, list) or not pairs:
                raise ValueError(f"Missing producer bindings at {ordinal}")
            bound = set()
            for pair in pairs:
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ValueError(f"Invalid producer binding at {ordinal}")
                number, expected_sha = pair
                if type(number) is not int or number in bound:
                    raise ValueError(f"Invalid or duplicate producer line at {ordinal}")
                if producers.get(number) != (expected_sha, cells):
                    raise ValueError(f"Producer row mismatch at {ordinal}, line {number}")
                bound.add(number)
                results.append((ordinal, identifier, digest, ordinal + 1, digest,
                                number, expected_sha, role))
            if bound != producer_lines[cells]:
                raise ValueError(f"Incomplete matching producer lines at {ordinal}")
            used_producers.update(bound)
    if len(seen_ordinals) != args.expected_originals or not seen_ordinals:
        raise ValueError("Projected population differs from expected original count")
    if len(seen_ordinals) != len(physical) or used_producers != producers.keys():
        raise ValueError("Unconsumed physical or producer lines")
    return sorted(results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("projection", "physical", "producer", "census", "release-manifest"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--census-sha256", required=True)
    parser.add_argument("--source", default="infores:bacdive")
    parser.add_argument("--predicate", required=True, action="append")
    parser.add_argument("--expected-originals", required=True, type=positive)
    parser.add_argument("--ordinal", type=positive, help="Require only this pilot original")
    args = parser.parse_args(argv)
    try:
        rows = verify(args)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(OUTPUT)
    writer.writerows(rows)


if __name__ == "__main__":
    main()
