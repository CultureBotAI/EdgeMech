"""Reconcile the verified 766 work-occurrence index with the 772 census, 2026-12-12.

The input manifest maps the names below to local paths. The pilot checks one
positive physical original. Full verifies the saved pilot, then writes only the
six original identities, changed DOI rows and summary. No release scan.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from join_portable_doi_census_20261211 import tsv_rows
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PINS = {
    "index_seal": "9a7242910faed0917d1427e36cf41e09d91520b4b18374fb0b44f5815993974f",
    "snapshot": "2927efd0ad8e844ef9b18d3508a18bce9f8aaa34949f2236e287a435426a9f3d",
    "prior": "1fe39d5ea17131e061aab167a7e70a29a405cd32d8aad9d07bcd59662f494906",
    "next": "f6eda4476a7e407d1b7f99b5c8eaa8a7c7f45902d8c2781ffadabb6e317fb157",
    "summary": "c96a8abcea4459809ddd4b44f2a006890376bee33b8046683bc3e34af91cbe97",
    "keys": "3f51a4758997e7d8d78238db14c57c0bb93664e4d69dc7035db2b47cb254a652",
    "records": "7838f9dee02536ab9b6a80574209e07fb10b909533c3aad1d94ba4a959d69dba",
    "bridge": "802ffc64ff19a39f94a0dfc0a1294f0e708be6f85360f0d2319b4c48baffda1b",
}
CONTROL = 6633012
PILOT_SHA = "081419df3077b19e80bec9387711bf8742c80e3490200fbba2aca1031a9779c7"


def encoded(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def ledger(blob):
    entries = {}
    for line in blob.decode().splitlines():
        ordinal, urn, sha, role = line.split("\t")
        n = int(ordinal)
        require(n > 0 and n not in entries, "Invalid or duplicate census ordinal")
        entries[n] = (urn, sha, role)
    return entries


def additions(before, after):
    require(all(after.get(n) == triple for n, triple in before.items()), "Predecessor differs")
    return {n: triple for n, triple in after.items() if n not in before}


def record_bridge(selected, rows):
    by_case = defaultdict(set)
    for row in rows:
        n = row["row_number"]
        require(
            n in selected and row["occurrence_id"] == selected[n][0], "Bridge identity mismatch"
        )
        by_case[n].add((row["bacdive_id"], row["locator_role"]))
    linked = {}
    for n in selected:
        matches = by_case[n]
        ids = {identifier for identifier, _ in matches}
        require(len(ids) <= 1, "Multiple BacDive records on one original")
        linked[n] = (next(iter(ids), None), sorted(role for _, role in matches))
    return linked


def cursor_check(rows, selected):
    for row in rows:
        cursor = row["first_outside_ordinal"]
        require(
            not cursor or int(cursor) not in selected, "A saved outside cursor needs replacement"
        )
        yield row


def measure(selected, blobs):
    bridge = pq.read_table(
        pa.BufferReader(blobs["bridge"]), filters=[("row_number", "in", list(selected))]
    )
    links = record_bridge(selected, bridge.to_pylist())
    by_record = defaultdict(set)
    for n, (identifier, _) in links.items():
        if identifier is not None:
            by_record[identifier].add(n)
    changed = defaultdict(set)
    case_keys = defaultdict(set)
    record_rows = 0
    for row in cursor_check(tsv_rows(blobs["records"]), selected):
        record_rows += 1
        for n in by_record.get(int(row["bacdive_id"]), ()):
            doi = row["doi"]
            changed[doi].add(n)
            case_keys[n].add(doi)

    original_rows = []
    for n, (urn, sha, role) in sorted(selected.items()):
        identifier, routes = links[n]
        if identifier is None:
            status = "no_explicit_record_locator"
        else:
            status = "record_with_doi" if case_keys[n] else "record_without_indexed_doi"
        original_rows.append(
            (n, urn, sha, role, status, identifier, "|".join(routes), len(case_keys[n]))
        )

    delta_rows = []
    prior_keys = prior_pairs = total_pairs = key_rows = 0
    for row in cursor_check(tsv_rows(blobs["keys"]), selected):
        key_rows += 1
        key = row["doi"]
        before = int(row["in_census766"])
        outside = int(row["outside_census766"])
        require(before + outside == int(row["eligible_originals"]), "Key population differs")
        prior_pairs += before
        total_pairs += before + outside
        prior_keys += before > 0
        if key in changed:
            ordinals = sorted(changed[key])
            shift = len(ordinals)
            require(shift <= outside, "Insufficient originals outside predecessor census")
            delta_rows.append(
                (
                    key,
                    "|".join(map(str, ordinals)),
                    before,
                    before + shift,
                    outside,
                    outside - shift,
                    row["first_outside_ordinal"],
                    row["first_outside_bacdive_id"],
                )
            )
    previous = json.loads(blobs["summary"])
    require(
        len(delta_rows) == len(changed)
        and key_rows == previous["doi_keys"]
        and record_rows == previous["doi_key_record_pairs"]
        and total_pairs == previous["doi_key_original_pairs"],
        "Incomplete baseline or delta",
    )
    shifted = sum(map(len, changed.values()))
    alias = previous["documented_aliases"]
    work_shifts = {(alias.get(key, key), n) for key, cases in changed.items() for n in cases}
    covered = previous["documented_originals_with_any_work"]
    report = {
        "source_sha256": PINS,
        "selected_additions": len(selected),
        "documented_originals_with_context_before": covered,
        "documented_originals_with_context_after": covered
        + sum(bool(case_keys[n]) for n in selected),
        "contextually_linked_keys_before": prior_keys,
        "contextually_linked_keys_after": prior_keys + sum(row[2] == 0 for row in delta_rows),
        "affected_distinct_doi_keys": len(changed),
        "doi_key_original_pairs_moved_inside": shifted,
        "doi_key_original_pairs_inside_before": prior_pairs,
        "doi_key_original_pairs_inside_after": prior_pairs + shifted,
        "doi_key_original_pairs_outside_after": total_pairs - prior_pairs - shifted,
        "doi_key_original_pairs_total": total_pairs,
        "documented_alias_work_original_pairs_moved_inside": len(work_shifts),
        "documented_alias_work_original_pairs_total": previous[
            "work_group_original_pairs_after_documented_aliases"
        ],
        "key_rows_checked_for_cursor_changes": key_rows,
        "key_record_rows_checked_for_cursor_changes": record_rows,
        "changed_work_cursors": 0,
        "changed_work_record_cursors": 0,
        "new_field_bindings": 0,
        "new_assessments_or_allocations": 0,
    }
    return report, original_rows, delta_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    pilot_path = args.out / "pilot.json"
    saved = checked_file(pilot_path, PILOT_SHA) if args.phase == "full" else None
    paths = json.loads(args.inputs.read_bytes())
    require(set(paths) == set(PINS), "Missing or unexpected operand")
    blobs = {name: checked_file(Path(paths[name]), sha) for name, sha in PINS.items()}
    prior, current = ledger(blobs["prior"]), ledger(blobs["next"])
    pending = additions(prior, current)
    require(len(prior) == 766 and len(current) == 772 and len(pending) == 6, "Wrong census cutoff")
    require(
        json.loads(blobs["snapshot"])["inputs"]["physical"][1] == PINS["prior"],
        "Previous index used a different physical census",
    )
    pilot = measure({CONTROL: pending[CONTROL]}, blobs)
    require(pilot[1][0][5] == 2354 and pilot[1][0][7] == 15, "Actual positive control differs")
    sample = encoded(
        {"ordinal": CONTROL, "report": pilot[0], "originals": pilot[1], "keys": pilot[2]}
    )
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.phase == "pilot":
        publish(pilot_path, sample, allow_identical=True)
        return
    require(saved == sample, "Persisted one-original pilot differs")
    report, originals, keys = measure(pending, blobs)
    require(pilot[1][0] in originals, "Pilot identity differs in full output")
    enrolled_control_keys = {row[0] for row in keys if str(CONTROL) in row[1].split("|")}
    require(enrolled_control_keys == {row[0] for row in pilot[2]}, "Pilot DOI membership differs")
    identity_table = as_tsv(
        (
            "ordinal",
            "occurrence_id",
            "row_sha256",
            "census_role",
            "bridge_status",
            "bacdive_id",
            "locator_roles",
            "contextual_doi_keys",
        ),
        originals,
    )
    key_table = as_tsv(
        (
            "doi",
            "added_ordinals",
            "in_census766",
            "in_census772",
            "outside_census766",
            "outside_census772",
            "first_outside_ordinal",
            "first_outside_bacdive_id",
        ),
        keys,
    )
    for name, data in (("originals.tsv", identity_table), ("key-deltas.tsv", key_table)):
        publish(args.out / name, data, allow_identical=True)
    report.update(
        pilot_sha256=digest(sample),
        originals_sha256=digest(identity_table),
        key_deltas_sha256=digest(key_table),
    )
    publish(args.out / "full.json", encoded(report), allow_identical=True)


if __name__ == "__main__":
    main()
