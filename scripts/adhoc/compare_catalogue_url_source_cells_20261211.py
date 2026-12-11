"""Check catalogue URL identity against its generating accession cell, EdgeMech #321, 2026-12-11.

Read pinned physical, source and historical emitter receipts. Report accession
multiplicity and case overlap only. No taxonomy, medium, or observation fields
are selected for the physical lookup or projected from the native objects.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from trace_missing_bacdive_emitters_20261209 import LOCATOR, pinned, require


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def load_input(plan, role):
    name, sha = plan["files"][role]
    return pinned(Path(name), sha)


def native_cells(groups, ids):
    """Use one-based item order across the frozen arrays, without their group keys."""
    positions = {key: [] for key in ids}
    position = 0
    for items in groups.values():
        require(isinstance(items, list), "Native record collection is malformed")
        for item in items:
            position += 1
            value = item.get("bacdive_id")
            if type(value) in (int, str) and str(value) in ids:
                positions[str(value)].append(position)
    return positions


def verify_emitter(proof, selection_sha, count):
    require(proof["selection_sha256"] == selection_sha, "Emitter selection differs")
    source = proof["source_files"]
    require(encoded(source["release_occurrences_by_source_multiplicity"]) ==
            encoded({"single_file": count}), "Expected one emitter per physical original")
    stats = source["by_transform_file"]["mediadive/edges.tsv"]
    totals = [source["release_occurrences_with_equal_key_multiplicity"],
              stats["source_rows_with_exact_publications"], stats["distinct_matching_keys"]]
    require(encoded(totals) == encoded([count] * len(totals)), "Earlier source match is incomplete")


def source_rows(plan, control):
    residual = list(csv.DictReader(io.StringIO(
        gzip.decompress(load_input(plan, "residual")).decode()), delimiter="\t"))
    missing = {int(r["row_number"]): (r["occurrence_id"], r["row_sha256"])
               for r in residual if r["record_resolution"] == "missing_raw_record"}
    summary = json.loads(load_input(plan, "selection"))
    expected = {str(r["bacdive_id"]): r["graph_occurrences"]
                for r in summary["unresolved_strains"] if r["raw_records"] == 0}
    proof = json.loads(load_input(plan, "emitter"))
    require(len(missing) == sum(expected.values()) == proof["source_files"]["distinct_release_keys"]
            == proof["release_occurrences_with_exact_bacdive_record_url"]
            and len(expected) == proof["selected_strain_ids"], "Missing catalogue cohort differs")
    verify_emitter(proof, plan["files"]["selection"][1], len(missing))
    if control:
        n = plan["control"]
        missing = {n: missing[n]}
    data = load_input(plan, "partition")
    require(plan["files"]["partition"][1] == proof["partition_sha256"], "Partition mismatch")
    table = pq.read_table(pa.BufferReader(data), columns=[
        "row_number", "row_sha256", "occurrence_id", "primary_knowledge_source", "publications"])
    result = {}
    for row in table.to_pylist():
        n = row["row_number"]
        if n in missing:
            require(n not in result and (row["occurrence_id"], row["row_sha256"]) == missing[n]
                    and row["primary_knowledge_source"] == "infores:bacdive", "Physical row differs")
            locator = row["publications"]
            key = locator.removeprefix(LOCATOR)
            require(key in expected and locator == LOCATOR + key, "Unexpected catalogue URL")
            result[n] = (*missing[n], key)
    require(result.keys() == missing.keys(), "Physical identity is absent")
    if not control:
        require(Counter(row[2] for row in result.values()) == expected, "Per-accession cohort differs")
    return result, proof


def measure(plan, control):
    rows, proof = source_rows(plan, control)
    raw = load_input(plan, "native")
    require(plan["files"]["native"][1] == proof["upstream"]["mediadive_raw_sha256"],
            "Archive differs from prior admitted input")
    ids = {v[2] for v in rows.values()}
    positions = native_cells(json.loads(raw), ids)
    freq = {key: len(cells) for key, cells in positions.items()}
    require(all(freq.values()), "No matched source accession")
    cohort = {}
    for line in load_input(plan, "census").decode().splitlines():
        n, urn, digest, role = line.split("\t")
        require(int(n) not in cohort, "Duplicate census row")
        cohort[int(n)] = (urn, digest, role)
    supplement = json.loads(load_input(plan, "mapped_supplement"))
    old = {row["ordinal"]: row["row_sha256"] for row in supplement["rows"]}
    ledger = hashlib.sha256()
    overlap = Counter()
    for n, (urn, digest, key) in sorted(rows.items()):
        cells = ",".join(map(str, positions[key]))
        ledger.update(f"{n}\t{urn}\t{digest}\t{key}\t{cells}\n".encode())
        if n in cohort:
            require(cohort[n][:2] == (urn, digest), "Physical census disagreement")
            overlap[cohort[n][2]] += 1
        if n in old:
            require(old[n] == digest, "Previously mapped row differs")
            overlap["prior_supplement"] += 1
    n = plan["control"]
    urn, digest, key = rows[n]
    require(freq[key] == 1, "Control does not have a unique native accession cell")
    return dict(control=dict(ordinal=n, occurrence_id=urn, row_sha256=digest, accession=key,
                             native_accession_cells=freq[key], raw_field="bacdive_id",
                             native_item_ordinal=positions[key][0]), physical_originals=len(rows),
                accession_ids=len(ids), native_cells=sum(freq.values()),
                originals_by_native_cell_count=dict(sorted(Counter(freq[v[2]] for v in rows.values()).items())),
                ids_by_native_cell_count=dict(sorted(Counter(freq.values()).items())),
                overlap=dict(overlap), census_originals=len(cohort),
                source_files_sha256={k: v[1] for k, v in plan["files"].items()},
                membership_sha256=ledger.hexdigest(), role="released_catalogue_url_accession",
                new_observation_field_bindings=0, new_article_assignments=0, scientific_reviews_added=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(pinned(args.manifest, args.sha256))
    pilot = measure(plan, True)
    report = pilot
    if args.phase == "full":
        require((args.out / "pilot.json").read_bytes() == encoded(pilot), "Stored control differs")
        report = measure(plan, False)
        require(report["control"] == pilot["control"], "Control changed during the batch")
    with (args.out / (args.phase + ".json")).open("xb") as stream:
        stream.write(encoded(report))


if __name__ == "__main__":
    main()
