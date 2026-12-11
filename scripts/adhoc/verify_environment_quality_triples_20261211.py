"""Independently compare saved environmental citation identities with physical census shards (#321, 2026-12-11).

Read the occurrence list, private immutable census, dated 724 enrollment and
514-row subclass addendum. Emit only counts, input pins, and exact historical matches.
"""
import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_environment_quality_citations_20261211 import FAMILY, PILOT, PREDICATE
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

CENSUS = "a2b8353349816fd067ab3a7112fd1c2f5ee9c02971591ea52f31e9b981cbdd2e"
TRIPLES = "ca52b011a35eedf39247eae8b7eef75a268284d5469c181b661e0c9fc9809247"
EXACT = ("task102-census-233-20261211/handoff/exact-724.tsv",
         "af434612d17724cd409bcaa54861661f964c3280d3aac0cc1aa49aa35e5a7294")
SUBCLASS = ("bacdive-residual-subclass-source-union-514-20261211/verified/full.json",
            "125ccee91a6633c5fbfcc2360ba796b9e258da6196dc362fb53bc99313d3c0b9")


def compare(root, census, triples, pilot):
    data = checked_file(triples, TRIPLES)
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    require(len(rows) == FAMILY.population and all(len({r[k] for r in rows}) == len(rows)
            for k in ("ordinal", "occurrence_id", "row_sha256")), "Nonunique physical list")
    manifest = json.loads(checked_file(census / "census-manifest.json", CENSUS))
    header = manifest["source"]["header"]
    exact = [r.split("\t") for r in checked_file(root / EXACT[0], EXACT[1]).decode().splitlines()]
    previous = {int(n): (uid, rowsha, label) for n, uid, rowsha, label in exact}
    subclass = {r["ordinal"] for r in json.loads(checked_file(root / SUBCLASS[0], SUBCLASS[1]))["rows"]}
    require(len(previous) == 724 and len(subclass) == 514, "Prior roster dimensions differ")
    grouped = defaultdict(list)
    for row in rows:
        n = int(row["ordinal"])
        if not pilot or n == PILOT:
            grouped[(n - 1) // 20000].append((n, row["occurrence_id"], row["row_sha256"]))
    matches, controls = [], []
    for i, selections in sorted(grouped.items()):
        part = manifest["partitions"][i]
        table = pq.read_table(pa.BufferReader(checked_file(census / part["path"], part["sha256"])),
                              columns=["row_number", "occurrence_id", "row_sha256", "source_row"])
        for ordinal, uid, sha in selections:
            require(part["first_row"] <= ordinal <= part["last_row"], "Wrong census interval")
            raw = table.slice(ordinal - part["first_row"], 1).to_pylist()[0]
            require((ordinal, uid, sha) == (raw["row_number"], raw["occurrence_id"], raw["row_sha256"])
                    and digest(raw["source_row"]) == sha, "Physical identities differ")
            field = dict(zip(header, raw["source_row"].decode().rstrip("\r\n").split("\t"), strict=True))
            require(field["primary_knowledge_source"] == "infores:bacdive" and field["predicate"] == PREDICATE
                    and field["relation"] == PREDICATE and ordinal not in subclass, "Different release family")
            if ordinal in previous:
                old_uid, old_sha, role = previous[ordinal]
                require((old_uid, old_sha) == (uid, sha), "Census ordinal conflation")
                matches.append([ordinal, uid, sha, role])
            if ordinal == PILOT:
                controls.append([ordinal, uid, sha, part["sha256"]])
    require(len(controls) == 1, "Missing pilot row")
    return {"physical_rows_verified": sum(map(len, grouped.values())), "partitions_verified": len(grouped),
            "exact_724_matches": matches, "subclass_514_overlap": 0, "control": controls[0],
            "inputs": {"physical_triples": TRIPLES, "census": CENSUS, "exact_724": EXACT[1], "subclass_514": SUBCLASS[1]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "folder"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    inputs = (args.root, args.census, args.folder / "physical-triples.tsv")
    control = compare(*inputs, True)
    if args.pilot:
        publish(args.folder / "physical-pilot.json", encode(control), allow_identical=True)
        return
    require(protected(args.verified_pilot) == encode(control), "Changed saved physical pilot")
    complete = compare(*inputs, False)
    require(complete["control"] == control["control"], "Full physical result differs from pilot")
    publish(args.folder / "physical-readback.json", encode(complete), allow_identical=True)


if __name__ == "__main__":
    main()
