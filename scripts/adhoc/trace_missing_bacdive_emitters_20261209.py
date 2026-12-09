"""Trace absent BacDive identifiers to admitted transform files, EdgeMech #307, 2026-12-09.

Inputs are the pinned release provenance receipt, two raw downloads, content
inventory and the accepted missing-ID selection. Emit only aggregate provenance.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

ADMISSION = "8a8453f2e899dc78ad90bd883ddd03db376f49685664f1bc1961ac80a7dd2547"
SELECTION = "5ebb6393f42c54f28c081da8b6b7763a9b9cdfc901eba51f52b0376c77c5420f"
JOIN = "68d047a4a9c5850f28a486dc3a291d118c47576fb655576070e7a23181768417"
PREFIX = "kgmicrobe.strain:bacdive_"
LOCATOR = "https://bacdive.dsmz.de/strain/"
KEY_FIELDS = ("subject", "predicate", "object", "primary_knowledge_source")
CANARY = 176393


def require(value, message):
    if not value:
        raise ValueError(message)


def pinned(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"Input hash mismatch: {path.name}")
    return data


def expected_input(admission, relative):
    matches = [info for path, info in admission["inputs"].items() if path.endswith("/" + relative)]
    require(len(matches) == 1, f"Expected unique admitted input for {relative}")
    return matches[0]


def selected_rows(inventory, evidence, phase):
    summary = json.loads(pinned(evidence / "bridge-full-catalog-summary-v2.json", SELECTION))
    join = json.loads(pinned(evidence / "issue310-certified-join-full.json", JOIN))
    require(join["join_summary_sha256"] == SELECTION and join["raw_sha256"] == RAW_SHA, "Selection scope mismatch")
    all_ids = {row["bacdive_id"]: row["graph_occurrences"] for row in summary["unresolved_strains"]
               if row["raw_records"] == 0}
    require(len(all_ids) == join["selected_strains"] == 769 and sum(all_ids.values()) == join["occurrences"] == 1171,
            "Incomplete historical missing-ID list")
    ids = {CANARY: all_ids[CANARY]} if phase == "canary" else all_ids
    desc, = join["verified_inventory_partitions"]
    manifest = json.loads(pinned(inventory / "manifest.json", join["inventory_sha256"]))
    part = manifest["partitions"][desc["index"]]
    require(desc["sha256"] == part["sha256"], "Inventory partition mismatch")
    data = pinned(inventory / part["path"], part["sha256"])
    selected = Counter()
    strains = Counter()
    table = pq.read_table(pa.BufferReader(data), columns=[*KEY_FIELDS, "publications", "occurrence_id"])
    occurrence_ids = set()
    for row in table.to_pylist():
        subject = row["subject"]
        if not subject.startswith(PREFIX) or not subject[len(PREFIX):].isdigit():
            continue
        strain = int(subject[len(PREFIX):])
        if strain not in ids:
            continue
        require(row["occurrence_id"] not in occurrence_ids, "Duplicate selected release occurrence")
        occurrence_ids.add(row["occurrence_id"])
        strains[strain] += 1
        key = tuple(row[field].encode() for field in KEY_FIELDS)
        selected[key, (row["publications"] or "").encode()] += 1
    require(strains == Counter(ids), "Inventory subject occurrence counts differ from the accepted selection")
    return selected, set(ids), desc["sha256"]


def scan_member(path, descriptor, subjects, keys):
    digest = hashlib.sha256()
    require(path.stat().st_size == descriptor["bytes"], f"Input size mismatch: {path.name}")
    found = Counter()
    with path.open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        names = header.rstrip(b"\r\n").split(b"\t")
        fields = [names.index(field.encode()) for field in KEY_FIELDS]
        require(fields[0] == 0, "Expected subject as the first input column")
        pubs = names.index(b"publications") if b"publications" in names else None
        for line in stream:
            digest.update(line)
            if line.partition(b"\t")[0] not in subjects:
                continue
            columns = line.rstrip(b"\r\n").split(b"\t")
            key = tuple(columns[i] for i in fields)
            if key in keys:
                found[key, columns[pubs] if pubs is not None else b""] += 1
    require(digest.hexdigest() == descriptor["sha256"], f"Admitted transform content changed: {path.name}")
    return found


def summarize(targets, by_file):
    keys = Counter()
    for (key, _), count in targets.items():
        keys[key] += count
    emitters = defaultdict(dict)
    reports = {}
    for name, rows in by_file.items():
        totals = Counter()
        for (key, _), count in rows.items():
            totals[key] += count
        for key, count in totals.items():
            emitters[key][name] = count
        reports[name] = {
            "transform_source_rows": sum(rows.values()),
            "distinct_matching_keys": len(totals),
            "release_occurrences_with_key": sum(keys[key] for key in totals),
            "source_rows_with_exact_publications": sum(count for pair, count in rows.items() if pair in targets),
            "release_occurrences_with_exact_publications": sum(count for pair, count in targets.items() if pair in rows),
        }
    categories = Counter()
    identical_pub = equal_count = 0
    for (key, pubs), count in targets.items():
        files = emitters[key]
        categories["no_matching_file" if not files else "single_file" if len(files) == 1 else "multiple_files"] += count
        if any((key, pubs) in by_file[name] for name in files):
            identical_pub += count
        if sum(files.values()) == keys[key]:
            equal_count += count
    return {"by_transform_file": reports, "release_occurrences_by_source_multiplicity": dict(categories),
            "release_occurrences_with_equal_key_multiplicity": equal_count,
            "release_occurrences_with_exact_publications": identical_pub,
            "distinct_release_keys": len(keys), "release_occurrences": sum(keys.values())}


def upstream(kgrepo, admission, ids):
    relative = "data/transformed/mediadive/source_finalization.json"
    final_sha = expected_input(admission, relative)["sha256"]
    final = json.loads(pinned(kgrepo / relative, final_sha))
    edge_sha = expected_input(admission, "data/transformed/mediadive/edges.tsv")["sha256"]
    require(final["members"]["edges.tsv"]["sha256"] == edge_sha, "Finalization names a different edge file")
    binding = final["consumed_inputs"]["mediadive_media_strains"]
    raw_relative = "data/raw/mediadive/media_strains.json"
    require(binding["path"].endswith("/" + raw_relative) and binding in final["inputs"], "Raw binding mismatch")
    raw = json.loads(pinned(kgrepo / raw_relative, binding["sha256"]))
    found = Counter()
    for groups in raw.values():
        for item in groups:
            identifier = item.get("bacdive_id")
            if type(identifier) is int and identifier in ids:
                found[identifier] += 1
    bd_ids = set()
    n = 0
    for _, row in iter_records(kgrepo / "data/raw/bacdive_strains.json"):
        n += 1
        if row["General"]["BacDive-ID"] in ids:
            bd_ids.add(row["General"]["BacDive-ID"])
    require(n == 99392 and not bd_ids, "Missing identifier reappeared in pinned BacDive download")
    return {"bacdive_raw_sha256": RAW_SHA, "bacdive_raw_records": n, "selected_ids_in_bacdive_download": len(bd_ids),
            "mediadive_finalization_sha256": final_sha, "mediadive_raw_sha256": binding["sha256"],
            "selected_ids_in_consumed_mediadive_input": len(found),
            "selected_ids_absent_from_consumed_mediadive_input": len(ids - set(found)),
            "raw_identifier_mentions_in_consumed_mediadive_input": sum(found.values())}


def run(kgrepo, inventory, evidence, admission_path, phase):
    admission = json.loads(pinned(admission_path, ADMISSION))
    targets, ids, part_sha = selected_rows(inventory, evidence, phase)
    keys = {key for key, _ in targets}
    subjects = {key[0] for key in keys}
    by_file = {}
    pins = {}
    for configured in admission["configured_graph_files"]:
        if not configured.endswith("edges.tsv"):
            continue
        relative = configured.split("/data/transformed/")[-1]
        require(relative not in by_file and not relative.startswith("/") and ".." not in Path(relative).parts,
                "Ambiguous configured transform file")
        descriptor = admission["inputs"][configured]
        by_file[relative] = scan_member(kgrepo / "data/transformed" / relative, descriptor, subjects, keys)
        pins[relative] = descriptor["sha256"]
    require(len(pins) == 27, "Expected all 27 configured edge members")
    locator_count = sum(count for (key, pubs), count in targets.items()
                        if pubs == LOCATOR.encode() + key[0][len(PREFIX):])
    return {"phase": phase, "selected_strain_ids": len(ids), "configured_edge_files_scanned": len(pins),
            "admission_sha256": ADMISSION, "selection_sha256": SELECTION, "missing_join_sha256": JOIN,
            "partition_sha256": part_sha, "admitted_edge_file_sha256": pins,
            "release_occurrences_with_exact_bacdive_record_url": locator_count,
            "source_files": summarize(targets, by_file), "upstream": upstream(kgrepo, admission, ids),
            "scientific_review_credit": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kgrepo", "inventory", "evidence", "admission"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.kgrepo, args.inventory, args.evidence, args.admission, args.phase), sort_keys=True))


if __name__ == "__main__":
    main()
