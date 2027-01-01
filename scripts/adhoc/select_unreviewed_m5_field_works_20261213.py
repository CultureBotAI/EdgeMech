"""Select physical witnesses for BacDive DOI works missing a public M5 field review.

EdgeMech coverage, 2026-12-13. Inputs are a JSON manifest of {path, sha256}
entries for coverage, seven, catalogue, mixed, public and release. The seven
input contains strict field pairs. The catalogue adds uniquely attributed
pairs. The complete release provides the producer and predicate of each row.

Emit one row per DOI with qualified non-subclass fields and zero strict public
M5 reviews. Choose a physical original outside the mixed census, preferring a
producer/predicate group without a public authored case, then one without a
mixed authored case, then the lowest ordinal. A work whose fields are all in
the mixed census has empty witness columns. --doi selects one work for a pilot.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryFile

PUBLIC_AUTHORED = {"authored", "authored_and_historical"}
AUTHORED = PUBLIC_AUTHORED | {"m1_only_six_axis"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def pinned_text(path, expected):
    """Read the exact verified bytes even if a producer replaces the input path."""
    with TemporaryFile() as snapshot:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
                snapshot.write(chunk)
        check(digest.hexdigest() == expected, f"Invalid input digest: {path.name}")
        snapshot.seek(0)
        binary = gzip.GzipFile(fileobj=snapshot, mode="rb") if path.suffix == ".gz" else snapshot
        with io.TextIOWrapper(binary, encoding="utf-8", newline="") as stream:
            yield stream


def named_rows(stream, required):
    rows = csv.DictReader(stream, delimiter="\t")
    names = rows.fieldnames or []
    check(len(names) == len(set(names)) and set(required).issubset(names), "Invalid TSV header")
    return rows


def read_ledger(binding):
    cases = {}
    with pinned_text(*binding) as stream:
        for number, occurrence, row_hash, role in csv.reader(stream, delimiter="\t"):
            ordinal = int(number)
            check(ordinal > 0 and ordinal not in cases, f"Invalid or repeated ordinal {number}")
            check(role in AUTHORED or role in {"historical_only", "reported_only"},
                  f"Unknown case role {role}")
            cases[ordinal] = (occurrence, row_hash, role)
    check(len({r[0] for r in cases.values()}) == len(cases), "Repeated census occurrence")
    return cases


def missing_works(binding, pilot):
    result = {}
    seen = set()
    counts = ("qualified_field", "qualified_field_in_census", "qualified_field_in_census_public_m5",
              "strict_reviewed_pair_public_m5")
    with pinned_text(*binding) as stream:
        for row in named_rows(stream, ("doi", *counts)):
            doi = row["doi"]
            if pilot is not None and doi != pilot:
                continue
            check(doi and doi not in seen, f"Repeated or empty work {doi!r}")
            seen.add(doi)
            qualified, mixed, public, reviewed = (int(row[name]) for name in counts)
            check(0 <= public <= mixed <= qualified and reviewed >= 0,
                  f"Invalid coverage counts for {doi}")
            if qualified and not reviewed:
                result[doi] = qualified, mixed, public
    check(pilot is None or pilot in result, f"Pilot {pilot} is absent or already covered")
    return result


def field_evidence(bindings, missing):
    identities = {}
    works = defaultdict(set)
    for name in ("seven", "catalogue"):
        required = ["ordinal", "occurrence_id", "row_sha256", "doi"]
        if name == "catalogue":
            required.append("attribution")
        with pinned_text(*bindings[name]) as stream:
            for row in named_rows(stream, required):
                if name == "catalogue":
                    role = row["attribution"]
                    check(role in {"unique_source_field", "alternative_fields_different_numbered_sources"},
                          f"Unknown catalogue attribution {role!r}")
                    if role != "unique_source_field":
                        continue
                doi = row["doi"]
                if doi not in missing:
                    continue
                ordinal = int(row["ordinal"])
                identity = row["occurrence_id"], row["row_sha256"]
                check(ordinal > 0 and all(identity), f"Invalid field identity at {ordinal}")
                check(identities.setdefault(ordinal, identity) == identity,
                      f"Conflicting field identities at {ordinal}")
                works[ordinal].add(doi)
    check(len({r[0] for r in identities.values()}) == len(identities),
          "A source occurrence appears at different ordinals")
    return identities, works


def physical_groups(path, release_sha, required):
    groups = {}
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        columns = header.decode("utf-8").rstrip("\r\n").split("\t")
        check(len(columns) == len(set(columns)), "Duplicate release column")
        predicate = columns.index("predicate")
        source = columns.index("primary_knowledge_source")
        for ordinal, line in enumerate(stream, 1):
            digest.update(line)
            if ordinal in required:
                check(hashlib.sha256(line).hexdigest() == required[ordinal][1],
                      f"Physical row hash mismatch at {ordinal}")
                cells = line.rstrip(b"\r\n").split(b"\t")
                groups[ordinal] = cells[source].decode(), cells[predicate].decode()
    check(digest.hexdigest() == release_sha, "Invalid complete release digest")
    check(groups.keys() == required.keys(), "Required ordinal outside the release")
    return groups


def authored_groups(ledger, groups):
    return {groups[n] for n, (_, _, role) in ledger.items()
            if role in AUTHORED}


def select(manifest, pilot, output):
    pins = json.loads(manifest.read_text())
    check(set(pins) == {"coverage", "seven", "catalogue", "mixed", "public", "release"},
          "Unexpected input manifest")
    bindings = {name: ((manifest.parent / pin["path"]).resolve(), pin["sha256"])
                for name, pin in pins.items()}
    missing = missing_works(bindings["coverage"], pilot)
    identities, works = field_evidence(bindings, missing)
    mixed, public = (read_ledger(bindings[n]) for n in ("mixed", "public"))
    for n, identity in public.items():
        check(n in mixed and mixed[n][:2] == identity[:2], f"Public census mismatch at {n}")
        role = identity[2]
        check(role != "m1_only_six_axis", f"M1-only role in public census at {n}")
        check(role not in PUBLIC_AUTHORED or mixed[n][2] in PUBLIC_AUTHORED,
              f"Public authored role missing from mixed census at {n}")
    required = {n: r[:2] for n, r in mixed.items()}
    for n, identity in identities.items():
        check(required.setdefault(n, identity) == identity, f"Field/census disagreement at {n}")
    check(len({r[0] for r in required.values()}) == len(required),
          "Occurrence assigned to different ordinals across census and field map")
    groups = physical_groups(*bindings["release"], required)
    public_groups, mixed_groups = (authored_groups(ledger, groups) for ledger in (public, mixed))
    fields, enrolled, public_enrolled = Counter(), Counter(), Counter()
    best = {}
    for n, dois in works.items():
        group = groups[n]
        if group[1] == "biolink:subclass_of":
            continue
        for doi in dois:
            fields[doi] += 1
            enrolled[doi] += n in mixed
            public_enrolled[doi] += n in public
            if n not in mixed:
                rank = group in public_groups, group in mixed_groups, n
                if doi not in best or rank < best[doi]:
                    best[doi] = rank
    rows = []
    for doi, expected in sorted(missing.items()):
        actual = fields[doi], enrolled[doi], public_enrolled[doi]
        check(actual == expected, f"Field/census totals differ for {doi}: {actual} != {expected}")
        choice = [""] * 7
        if doi in best:
            public_group, mixed_group, n = best[doi]
            choice = [n, *identities[n], *groups[n], int(public_group), int(mixed_group)]
        rows.append([doi, *actual, fields[doi] - enrolled[doi], *choice])
    check(not output.exists(), f"Output already exists: {output}")
    temp = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output.parent,
                              delete=False)
    staged = Path(temp.name)
    try:
        with temp:
            writer = csv.writer(temp, delimiter="\t", lineterminator="\n")
            writer.writerow(["doi", "qualified", "in_mixed", "in_public_m5", "outside_mixed",
                             "ordinal", "occurrence_id", "row_sha256", "source", "predicate",
                             "group_has_public_m5_authored", "group_has_mixed_authored"])
            writer.writerows(rows)
        output.hardlink_to(staged)
    finally:
        staged.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--doi")
    args = parser.parse_args()
    select(args.manifest, args.doi, args.output)
