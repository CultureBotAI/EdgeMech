"""Compare Task208 held-body works with eligible release-wide source-field evidence.

EdgeMech #321, 2026-12-12. Inputs are the frozen holdings TSV, exact census,
seven-source lookup, catalogue supplement, scope receipt and merged release.
Write one work table, qualifying original/DOI pairs, categories and totals.
"""

import argparse
import bisect
import csv
import gzip
import hashlib
import json
import sqlite3
import tempfile
import zlib
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

PAIR_COLS = ["doi", "ordinal", "occurrence_id", "row_sha256", "family", "qualification", "census"]
SINGLE_FIELD = {
    "single_matching_field",
    "unique_source_field",
    "single_matching_bactotraits_field",
    "reconstructed_single_generating_field",
}
COLS = [
    "doi",
    "selected_record",
    "selection_route",
    "selected_ordinal",
    "selected_field_coverage",
    "m1_body",
    "m5_body",
    "all_indexed_pairs",
    "sole_or_all_pairs",
    "single_field_pairs",
    "enrolled_pairs",
    "outside_pairs",
    "enrolled_single",
    "outside_single",
]
WITNESS = ["ordinal", "occurrence_id", "row_sha256", "family", "qualification"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_census(path):
    census = {}
    with path.open() as stream:
        for ordinal, occ, row_hash, role in csv.reader(stream, delimiter="\t"):
            ordinal = int(ordinal)
            require(
                ordinal > 0
                and ordinal not in census
                and role
                in {"authored", "authored_and_historical", "historical_only", "reported_only"},
                "Invalid or duplicated census record",
            )
            census[ordinal] = (occ, row_hash, role)
    require(census, "Empty census")
    require(len({r[0] for r in census.values()}) == len(census), "Reused census occurrence")
    return census


def body_rows(path, pilot):
    with gzip.open(path, "rt") as stream:
        seen = set()
        rows = {}
        for row in csv.DictReader(stream, delimiter="\t"):
            doi = row["doi"]
            require(doi and doi not in seen, "Repeated or empty DOI key in holdings")
            seen.add(doi)
            flags = [(row[host + "_bytes"], row[host + "_body"]) for host in ("m1", "m5")]
            if row["measurement"] == "unmeasured":
                require(all(pair == ("", "") for pair in flags), "Unmeasured holdings carry flags")
                continue
            require(
                row["measurement"] in {"native", "native_and_external", "external"},
                "Unknown holdings scope",
            )
            require(
                all(pair in {("0", "0"), ("1", "0"), ("1", "1")} for pair in flags),
                "Invalid holdings flags",
            )
            if "1" in (row["m1_body"], row["m5_body"]) and (pilot is None or doi == pilot):
                require(
                    row["field_coverage"] in {"other", "gained", "retained"}, "Invalid coverage"
                )
                if row["measurement"] in {"native", "native_and_external"}:
                    rows[doi] = row
    require(rows, "No held-body DOI selected")
    return rows


def catalogue_rows(path, keys):
    supplement = defaultdict(dict)
    with path.open() as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            doi = row["doi"]
            if doi not in keys:
                continue
            ordinal = int(row["ordinal"])
            quality = row["attribution"]
            require(
                ordinal not in supplement[doi] and row["pair_in_seven"] == "0",
                "Duplicate or overlapping catalogue pair",
            )
            require(
                quality in {"unique_source_field", "alternative_fields_different_numbered_sources"},
                "Unknown catalogue attribution",
            )
            supplement[doi][ordinal] = (
                row["occurrence_id"],
                row["row_sha256"],
                "catalogue level one",
                quality,
                int(quality == "unique_source_field"),
            )
    return supplement


def verify_physical(args, identities):
    scope_bytes = args.scope.read_bytes()
    scope = json.loads(scope_bytes)
    receipt_bytes = args.receipt.read_bytes()
    receipt = json.loads(receipt_bytes)
    release_bytes = args.release_manifest.read_bytes()
    release = json.loads(release_bytes)
    member = "merged-kg_edges.tsv"
    expected = release["members"][member]
    require(
        digest(receipt_bytes) == args.receipt_sha256
        and digest(scope_bytes) == receipt["selected_manifest_sha256"]
        and scope["phase"] == "full"
        and receipt["compared_every_ordinal_to_source"]
        and receipt["disjoint_and_exhaustive"]
        and scope["edge_member_sha256"] == expected["sha256"]
        and scope["release_manifest_sha256"] == digest(release_bytes),
        "Mismatched scope or release receipt",
    )
    coverage = set()
    ordered = sorted(identities)
    for shard in scope["partitions"]:
        low, high = shard["first"], shard["last"]
        subset = ordered[bisect.bisect_left(ordered, low) : bisect.bisect_right(ordered, high)]
        if not subset:
            continue
        compressed = (args.scope.parent / shard["file"]).read_bytes()
        require(digest(compressed) == shard["sha256"], "Scope shard mismatch")
        bits = zlib.decompress(compressed)
        require(digest(bits) == shard["bitmap_sha256"], "Scope bitmap mismatch")
        for n in subset:
            require(
                n not in coverage and bits[(n - low) // 8] & (1 << ((n - low) % 8)),
                f"Excluded or multiply covered original {n}",
            )
            coverage.add(n)
    require(coverage == identities.keys(), "Unverified eligible original")
    checked = set()
    n = 0
    with (args.release_manifest.parent / member).open("rb") as stream:
        whole = hashlib.sha256(next(stream))
        for n, raw in enumerate(stream, 1):
            whole.update(raw)
            if n not in identities:
                continue
            row_hash = digest(raw)
            occ = occurrence_id(
                manifest_sha256=scope["release_manifest_sha256"],
                member=member,
                member_sha256=expected["sha256"],
                row_number=n,
                row_sha256=row_hash,
            )
            require((occ, row_hash) == identities[n], f"Wrong physical identity for {n}")
            checked.add(n)
    require(
        whole.hexdigest() == expected["sha256"] and n == expected["rows"] and checked == coverage,
        "Release digest, row count or checked originals differ",
    )
    return {
        "count": len(checked),
        "release_manifest_sha256": digest(release_bytes),
        "edge_member_sha256": expected["sha256"],
        "scope_manifest_sha256": digest(scope_bytes),
    }


def writer(stream):
    return csv.writer(stream, delimiter="\t", lineterminator="\n")


def export(args, out):
    rows = body_rows(args.holdings, args.only_doi)
    supplement = catalogue_rows(args.catalogue, rows)
    census = read_census(args.census)
    identities = {}
    classes = Counter()
    cohorts = defaultdict(Counter)
    included = set()
    single_field_originals = set()
    single_field_enrolled = set()
    with (
        closing(sqlite3.connect(args.lookup.resolve().as_uri() + "?mode=ro", uri=True)) as db,
        (out / "works.tsv").open("w") as works,
        (out / "pairs.tsv").open("w") as pair_file,
    ):
        work_writer = writer(works)
        pair_writer = writer(pair_file)
        work_writer.writerow(COLS + [f"{s}_{f}" for s in ("enrolled", "outside") for f in WITNESS])
        pair_writer.writerow(PAIR_COLS)
        for doi, row in sorted(rows.items()):
            records = dict(supplement[doi])
            for ordinal, occ, row_hash, family, q, strong in db.execute(
                "SELECT ordinal,occurrence_id,row_sha256,family,qualification,sole_or_all FROM lookup "
                "WHERE doi=? ORDER BY ordinal",
                (doi,),
            ):
                require(ordinal not in records, "Overlapping indexed original/DOI")
                require(strong in {0, 1}, "Invalid sole-or-all flag")
                records[ordinal] = (occ, row_hash, family, q, strong)
            membership = {True: [], False: []}
            n_single = Counter()
            for n, (occ, row_hash, family, q, strong) in sorted(records.items()):
                if not strong:
                    continue
                require(
                    identities.setdefault(n, (occ, row_hash)) == (occ, row_hash),
                    f"Inconsistent original identity at {n}",
                )
                entry = census.get(n)
                require(
                    entry is None or entry[:2] == (occ, row_hash), f"Conflicting census row {n}"
                )
                enrolled = entry is not None
                role = entry[2] if enrolled else "outside"
                if enrolled:
                    included.add(n)
                if q in SINGLE_FIELD:
                    n_single[enrolled] += 1
                    single_field_originals.add(n)
                    if enrolled:
                        single_field_enrolled.add(n)
                classes[family, q, role] += 1
                pair_writer.writerow([doi, n, occ, row_hash, family, q, role])
                membership[enrolled].append((n, occ, row_hash, family, q))

            n_in, n_out = [len(membership[flag]) for flag in (True, False)]
            n_strong = n_in + n_out
            selected = records.get(int(row["chosen_ordinal"]))
            baseline = row["field_coverage"] != "other"
            require(baseline == bool(selected and selected[-1]), f"Field plan differs for {doi}")
            result = [
                doi,
                row["record"],
                row["route"],
                row["chosen_ordinal"],
                row["field_coverage"],
                row["m1_body"],
                row["m5_body"],
                len(records),
                n_strong,
                sum(n_single.values()),
                n_in,
                n_out,
                n_single[True],
                n_single[False],
            ]
            for flag in (True, False):
                result.extend(membership[flag][0] if membership[flag] else [""] * len(WITNESS))
            work_writer.writerow(result)
            for group in ("all", row["field_coverage"]):
                for host in ["either"] + [h for h in ("m1", "m5") if row[h + "_body"] == "1"]:
                    c = cohorts[group, host]
                    c.update(
                        keys=1,
                        strong_keys=int(bool(n_strong)),
                        enrolled_keys=int(bool(n_in)),
                        outside_keys=int(bool(n_out)),
                        single_field_keys=int(bool(sum(n_single.values()))),
                        strong_pairs=n_strong,
                        enrolled_pairs=n_in,
                        outside_pairs=n_out,
                    )

    physical = verify_physical(args, identities)
    with (out / "by-source.tsv").open("w") as stream:
        w = writer(stream)
        w.writerow(["family", "qualification", "census", "pairs"])
        w.writerows([*key, count] for key, count in sorted(classes.items()))
    summary = {
        "only_doi": args.only_doi,
        "census": len(census),
        "physical": physical,
        "unique_qualified_originals": len(identities),
        "unique_enrolled": len(included),
        "unique_outside": len(identities) - len(included),
        "unique_single_field_originals": len(single_field_originals),
        "unique_single_field_enrolled": len(single_field_enrolled),
        "cohorts": {
            group: {host: dict(counts) for (g, host), counts in cohorts.items() if g == group}
            for group, _ in cohorts
        },
    }
    (out / "summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in (
        "holdings",
        "catalogue",
        "census",
        "lookup",
        "scope",
        "receipt",
        "release-manifest",
        "out",
    ):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--only-doi")
    args = parser.parse_args()
    require(not args.out.exists(), "Output already exists")
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        payload = Path(tmp) / "result"
        payload.mkdir()
        export(args, payload)
        payload.rename(args.out)
