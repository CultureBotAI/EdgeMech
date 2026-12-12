"""Check 194 selected LPSN DOI keys against September BacDive release bytes, #321, 2026-12-12.

Read pinned released.tsv and field.tsv selections plus the frozen release and scope. Run pilot
before full. Each private JSON report retains the physical identity and publication cell of each
verified ordinal. Source-field attribution comes from the input maps.
"""

import argparse
import csv
import io
import sqlite3
from contextlib import closing
from pathlib import Path

import verify_bacdive_field_doi_physical_20261212 as physical
from authored_publication_worklist_20261210 import encoded
from bacdive_direct_field_population_20261211 import protected
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

FILES = ("released.tsv", "field.tsv")
PINS = {
    "pilot": (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "1564002a1dbac7d027c9c307573319367882bc0860d9351326ba1fb747f40c20",
    ),
    "full": (
        "9fd7845701d9a0cd648aeeeb66e393afbc3a73b3019a11eafc6b7145b974b326",
        "5e55e8dc80d50923f90e3f308ec5d06a9991e7d61533d2946b9d7c4011f2039e",
    ),
}
CONTROL = 6854015
CONTROL_DOI = "10.1099/ijs.0.64169-0"


def selection(literal, field):
    rows = {}
    for kind, data in (("literal", literal), ("field", field)):
        if not data:
            continue
        reader = csv.DictReader(io.StringIO(data.decode()), delimiter="\t", quoting=csv.QUOTE_NONE)
        columns = reader.fieldnames or []
        required = {"ordinal", "occurrence_id", "row_sha256", "predicate", "doi"}
        if kind == "field":
            required.add("release_doi")
        require(required <= set(columns) and len(columns) == len(set(columns)), "Bad source header")
        for row in reader:
            require(None not in row and None not in row.values(), "Bad source row width")
            n = int(row["ordinal"])
            require(n > 0 and n not in rows, f"Invalid or repeated ordinal {n}")
            doi = row["doi"]
            require(physical.release_keys(doi.encode()) == {doi}, "Unnormalized source work")
            released = doi if kind == "literal" else row["release_doi"] or None
            require(kind != "field" or doi != released, "Input roles overlap")
            expected = (n, row["occurrence_id"], row["row_sha256"], row["predicate"], released)
            rows[n] = (expected, kind, doi)
    return rows


def inspect(mode, release, scope_dir, selections):
    pins = dict(zip(FILES, PINS[mode], strict=True))
    rows = selection(*(checked_file(selections / mode / name, pin) for name, pin in pins.items()))
    require(CONTROL in rows and rows[CONTROL][1:] == ("field", CONTROL_DOI), "Wrong pilot original")
    if mode == "pilot":
        rows = {CONTROL: rows[CONTROL]}
    expected_total, expected_literal = (1, 0) if mode == "pilot" else (3764, 2976)
    require(len(rows) == expected_total, "Unexpected selection cardinality")
    member, scope, bits = physical.checked_scope(release, scope_dir)
    verified = []

    def retain(expected, publications):
        n, urn, row_hash, predicate, release_doi = expected
        _, kind, doi = rows[n]
        verified.append(
            dict(
                ordinal=n,
                occurrence_id=urn,
                row_sha256=row_hash,
                predicate=predicate,
                selected_doi=doi,
                source_role=kind,
                release_doi=release_doi,
                release_publications=publications,
            )
        )

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE originals(ordinal INTEGER PRIMARY KEY, occurrence_id, "
            "row_sha256, predicate, release_doi)"
        )
        db.executemany("INSERT INTO originals VALUES (?,?,?,?,?)", (v[0] for v in rows.values()))
        with (release / physical.MEMBER_NAME).open("rb") as stream:
            count, doi_cells, _ = physical.compare(stream, member, db, bits, on_verified=retain)
    require(count == len(verified) == expected_total, "Incomplete release readback")
    literal_count = sum(row["source_role"] == "literal" for row in verified)
    require(doi_cells == literal_count == expected_literal, "Unexpected release DOI count")
    return dict(
        mode=mode,
        inputs=pins,
        release_manifest_sha256=physical.RELEASE,
        member_sha256=member["sha256"],
        member_bytes=member["bytes"],
        member_rows=member["rows"],
        scope_rule=scope["rule"],
        scope_manifest_sha256=physical.SCOPE,
        scope_receipt_sha256=physical.ELIGIBILITY_RECEIPT,
        scope_partitions=len(bits[0]),
        scope_eligible=scope["eligible"],
        scope_excluded=scope["excluded"],
        originals_verified=count,
        originals_with_literal_release_doi=doi_cells,
        originals_without_release_doi=count - doi_cells,
        rows=verified,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=PINS)
    for name in ("release", "scope", "selections", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    for source in (args.release, args.scope, args.selections):
        source = source.resolve()
        require(
            not out.is_relative_to(source) and not source.is_relative_to(out),
            "Output must be separate from inputs",
        )
    out.mkdir(mode=0o700, exist_ok=True)
    pilot_path = out / "physical-pilot.json"
    if args.mode == "full":
        pilot_bytes = protected(pilot_path)
        pilot = inspect("pilot", args.release, args.scope, args.selections)
        require(pilot_bytes == encoded(pilot), "Persisted pilot differs")
    result = inspect(args.mode, args.release, args.scope, args.selections)
    if args.mode == "full":
        require(
            [r for r in result["rows"] if r["ordinal"] == CONTROL] == pilot["rows"],
            "Full release original differs from pilot",
        )
        result["pilot_sha256"] = digest(pilot_bytes)
    publish(out / f"physical-{args.mode}.json", encoded(result), allow_identical=True)


if __name__ == "__main__":
    main()
