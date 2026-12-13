"""Index BacDive citation works by eligible physical originals for M5 review, 2026-12-12.

Inputs are the frozen explicit locator bridge, literal DOI mentions and a pinned
census contract. The default reproduces the Task157 index.
"""

import argparse
import json
import shutil
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pyarrow as pa
from append_pubmed_doi_spellings_20261211 import as_tsv
from bacdive_private_report_20261210 import publish
from check_release_bacdive_bridge_20261209 import fingerprint
from export_typed_bacdive_doi_roster_20261209 import gzip_bytes
from index_bacdive_position_inputs_20261213 import planner_path, position_inputs
from join_portable_doi_census_20261211 import data_inputs, read_snapshot, tsv_rows
from verify_bacdive_med_completeness_20261210 import checked_file, require
from verify_position_index_census_20261213 import verify_ledger

SNAPSHOT = (
    "doi-census-coverage-766-journal-v10-20261212/snapshot.json",
    "2927efd0ad8e844ef9b18d3508a18bce9f8aaa34949f2236e287a435426a9f3d",
)
ELIGIBLE = (
    "eligible-bacdive-full.json",
    "dcfb42dcbc256476b52574e352f7b7c8d25754a4202d9e7f1f376a8c44a6fd24",
)
LITERAL = (
    "all-bacdive-doi-locators/full/manifest.json",
    "89b8c8ecf7001752a3b79f6e5ce720922f6dc2d80895bfae226a29b3120251a6",
)
BRIDGE = (
    "bridge-full/manifest.json",
    "fc04ce94cd0c342ca57f42528c62e5d3e5ee4ad4278f766eb217885a998a9fad",
)
CONTROL = "10.37527/2005.55.2.009"
HOLDINGS = (
    "portable-bacdive-doi-731-1100-20261211/literal-doi-holdings.tsv.gz",
    "b3aaec9e2cc1eaace5fb0aa16726308f7d6f0ea5b4de495e716a3d00ea408832",
)
ROLES = (
    "reference_doi",
    "bibliography_doi",
    "record_pmid_only_reference",
    "record_pmid_only_bibliography",
    "record_numbered_title",
)
WORK_COLUMNS = (
    "doi",
    "bacdive_records",
    "eligible_originals",
    "in_census766",
    "outside_census766",
    "first_ordinal",
    "first_outside_ordinal",
    "first_outside_bacdive_id",
    *ROLES,
)
RECORD_COLUMNS = (
    "doi",
    "raw_record_index",
    "bacdive_id",
    "source_roles",
    "eligible_originals",
    "in_census766",
    "first_ordinal",
    "first_outside_ordinal",
)


def checked_parquet(path, sha, run_dir, *, snapshot_name=None):
    snapshot = run_dir / (snapshot_name or path.name)
    shutil.copyfile(path, snapshot)
    require(fingerprint(snapshot) == sha, f"Different retained parquet {path.name}")
    return str(snapshot)


def sources(root, run_dir, planner=None):
    literal, bridge, scope = [
        json.loads(checked_file(root / path, sha)) for path, sha in (LITERAL, BRIDGE, ELIGIBLE)
    ]
    require(
        literal["eligibility_join_sha256"] == ELIGIBLE[1]
        and literal["locator_bridge_manifest_sha256"] == BRIDGE[1]
        and literal["locator_bridge_sha256"] == scope["bridge_sha256"] == bridge["sha256"],
        "Unlinked inventories",
    )
    totals = scope["graph_occurrences"]
    require(
        totals["excluded"]["any_explicit_locator"] == 0
        and bridge["counts"]["multiple_strain_rows"] == 0
        and totals["eligible"]["any_explicit_locator"] == bridge["counts"]["matched_rows"],
        "Ambiguous record or eligibility",
    )
    folder = (root / LITERAL[0]).parent

    def literal_snapshot(name):
        filename = name + ".parquet"
        expected = literal[name]["sha256"]
        path = folder / filename
        if planner is not None:
            require(planner[name]["sha256"] == expected, f"{name} differs from the frozen manifest")
            path = planner_path(root, planner, name)
        return checked_parquet(path, expected, run_dir, snapshot_name=filename)

    return (
        literal_snapshot("mentions"),
        literal_snapshot("witnesses"),
        checked_parquet(root / "bridge-full/locators.parquet", bridge["sha256"], run_dir),
        totals["eligible"],
    )


def work_records(db, mentions, witnesses, external, selected):
    ids = dict(
        db.execute("SELECT record_index,bacdive_id FROM read_parquet(?)", [witnesses]).fetchall()
    )
    require(len(ids) == len(set(ids.values())) == 99392, "Unexpected record identities")
    links = defaultdict(lambda: defaultdict(set))
    only_work = " AND normalized_doi = ?" if selected else ""
    rows = db.execute(
        "SELECT DISTINCT normalized_doi,record_index,bacdive_id,role FROM read_parquet(?) WHERE true"
        + only_work,
        [mentions, selected] if selected else [mentions],
    ).fetchall()
    for key, index, identifier, role in rows:
        require(ids[index] == identifier and role in ROLES[:2], "Conflicting literal mention")
        links[key][index].add(role)
    for pointer, pairs in external.items():
        index = int(pointer[1:])
        require(pointer == f"/{index}" and index in ids, "Unknown native record")
        for key, role in pairs:
            if selected is None or selected == key:
                require(role in ROLES[2:], "Unexpected external route")
                links[key][index].add(role)
    return ids, links


def populations(db, bridge, entries, wanted_ids):
    db.register(
        "census",
        pa.table(
            {"n": [r["ordinal"] for r in entries], "urn": [r["occurrence_id"] for r in entries]}
        ),
    )
    subset = "WHERE l.bacdive_id IN (SELECT unnest(?))" if wanted_ids is not None else ""
    rows = db.execute(
        f"""SELECT l.bacdive_id, count(DISTINCT l.row_number),
                   count(DISTINCT c.n), min(l.row_number), min(l.row_number) FILTER (WHERE c.n IS NULL),
                   count(*) FILTER (WHERE c.urn <> l.occurrence_id)
            FROM read_parquet(?) l LEFT JOIN census c ON c.n=l.row_number
            {subset} GROUP BY l.bacdive_id""",
        [bridge, wanted_ids] if wanted_ids is not None else [bridge],
    ).fetchall()
    require(
        all(wrong == 0 for *_, wrong in rows), "Census occurrence differs from explicit locator"
    )
    return {
        identifier: (total, enrolled, first, outside)
        for identifier, total, enrolled, first, outside, _ in rows
    }


def tabulate(keys, ids, links, population):
    works, records = [], []
    literal_records, linked_records = set(), set()
    for key in keys:
        total = enrolled = 0
        counts = Counter()
        firsts, available = [], []
        for index, roles in sorted(links[key].items()):
            identifier = ids[index]
            count, reviewed, first, outside = population[identifier]
            linked_records.add(identifier)
            if roles.intersection(ROLES[:2]):
                literal_records.add(identifier)
            for role in roles:
                counts[role] += count
            total += count
            enrolled += reviewed
            firsts.append(first)
            if outside is not None:
                available.append((outside, identifier))
            records.append(
                (key, index, identifier, "|".join(sorted(roles)), count, reviewed, first, outside)
            )
        earliest, record = min(available, default=(None, None))
        works.append(
            (
                key,
                len(links[key]),
                total,
                enrolled,
                total - enrolled,
                min(firsts, default=None),
                earliest,
                record,
                *(counts[r] for r in ROLES),
            )
        )
    summary = dict(
        doi_keys=len(keys),
        doi_key_record_pairs=len(records),
        represented_records=len(linked_records),
        eligible_originals_with_any_work=sum(population[i][0] for i in linked_records),
        eligible_originals_with_literal_work=sum(population[i][0] for i in literal_records),
        originals_newly_reachable_through_external_work=sum(
            population[i][0] for i in linked_records - literal_records
        ),
        documented_originals_with_any_work=sum(population[i][1] for i in linked_records),
        doi_key_original_pairs=sum(w[2] for w in works),
        doi_keys_with_an_outside_original=sum(w[4] > 0 for w in works),
    )
    return works, records, summary


def collect(db, mentions, witnesses, bridge, entries, external, selected):
    ids, links = work_records(db, mentions, witnesses, external, selected)
    if selected == CONTROL or (selected is None and CONTROL in links):
        require(
            set(links[CONTROL]) == {5080, 12588, 14416, 60524}
            and all(v == {"record_pmid_only_bibliography"} for v in links[CONTROL].values()),
            "Journal control changed",
        )
    if selected is not None:
        require(bool(links.get(selected)), "Pilot DOI has no source records")
    subset = [ids[i] for i in links[selected]] if selected is not None else None
    population = populations(db, bridge, entries, subset)
    return ids, links, population


def census_columns(columns, count):
    return tuple(c.replace("census766", f"census{count}") for c in columns)


def control_bytes(ids, links, population, selected, census_size):
    works, records, _ = tabulate([selected], ids, links, population)
    return (
        as_tsv(census_columns(WORK_COLUMNS, census_size), works),
        as_tsv(census_columns(RECORD_COLUMNS, census_size), records),
    )


def reconciled_counts(ids, links, population, aliases):
    groups = defaultdict(set)
    for key, records in links.items():
        groups[aliases.get(key, key)].update(records)
    return {
        "documented_aliases": aliases,
        "work_groups_after_documented_aliases": len(groups),
        "work_group_original_pairs_after_documented_aliases": sum(
            population[ids[record]][0] for group in groups.values() for record in group
        ),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "out"):
        cli.add_argument("--" + name, required=True, type=Path)
    inputs = cli.add_mutually_exclusive_group()
    inputs.add_argument("--snapshot", nargs=2, metavar=("PATH", "SHA256"), default=SNAPSHOT,
                     help="Census contract (relative paths resolve under --root) and expected SHA-256")
    inputs.add_argument("--position-inputs", nargs=2, metavar=("PATH", "SHA256"),
                        help="Use the pinned position planner's inputs JSON and physical ledger")
    cli.add_argument("--release-dir", type=Path,
                     help="Frozen release containing manifest.json and merged-kg_edges.tsv (planner mode)")
    cli.add_argument("--pilot-doi", default=CONTROL, help="One normalized work key from the contract")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = cli.parse_args()
    if bool(args.position_inputs) != bool(args.release_dir):
        cli.error("--position-inputs and --release-dir must be supplied together")
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as run_dir:
        generate(args, Path(run_dir))


def generate(args, run_dir):
    contract_path, contract_sha = args.position_inputs or args.snapshot
    planner = (
        json.loads(checked_file(args.root / contract_path, contract_sha))
        if args.position_inputs else None
    )
    mentions, witnesses, bridge, totals = sources(args.root, run_dir, planner)
    if args.position_inputs:
        keys, entries, external = position_inputs(args.root, planner, mentions)
        verify_ledger(args.root, args.release_dir, entries)
    else:
        snapshot = read_snapshot(args.root / contract_path, contract_sha)
        keys, entries, _, external, _ = data_inputs(args.root, snapshot)
    require(args.pilot_doi in keys, "Pilot DOI absent from the census contract")
    with duckdb.connect(config={"threads": 2, "memory_limit": "768MB"}) as db:
        pilot = collect(db, mentions, witnesses, bridge, entries, external, args.pilot_doi)
    census_size = len(entries)
    control, control_records = control_bytes(*pilot, args.pilot_doi, census_size)
    if args.pilot:
        publish(args.out / "pilot-work.tsv", control, allow_identical=True)
        publish(args.out / "pilot-records.tsv", control_records, allow_identical=True)
        return
    require(
        (args.verified_pilot / "pilot-work.tsv").read_bytes() == control
        and (args.verified_pilot / "pilot-records.tsv").read_bytes() == control_records,
        "Persisted journal pilot differs",
    )
    with duckdb.connect(config={"threads": 2, "memory_limit": "768MB"}) as db:
        ids, links, population = collect(db, mentions, witnesses, bridge, entries, external, None)
    require(
        control_bytes(ids, links, population, args.pilot_doi, census_size) == (control, control_records),
        "Full work or record output differs from the verified pilot",
    )
    require(
        set(keys) == set(links)
        and sum(row[0] for row in population.values()) == totals["any_explicit_locator"],
        "Work or occurrence population differs",
    )
    works, records, result = tabulate(keys, ids, links, population)
    aliases = {
        row["literal_doi"]: row["evidence_work_doi"]
        for row in tsv_rows(checked_file(args.root / HOLDINGS[0], HOLDINGS[1]))
        if row["work_key_basis"] == "documented_alias"
    }
    require(len(aliases) == 4 and aliases.keys() <= links.keys(), "Documented alias roster differs")
    result.update(reconciled_counts(ids, links, population, aliases))
    require(
        result["eligible_originals_with_literal_work"] == totals["any_bibliographic_locator"],
        "Literal control differs",
    )
    result.update(
        scope="Distinct eligible originals with explicit BacDive record locators; record-level citation context",
        locator_originals=totals["any_explicit_locator"],
        documented_cutoff=len(entries),
        input_contract_sha256=contract_sha,
        review_increment=0,
        field_binding_increment=0,
    )
    publish(
        args.out / "works.tsv.gz", gzip_bytes(as_tsv(census_columns(WORK_COLUMNS, census_size), works)),
        allow_identical=True,
    )
    publish(
        args.out / "work-records.tsv.gz",
        gzip_bytes(as_tsv(census_columns(RECORD_COLUMNS, census_size), records)),
        allow_identical=True,
    )
    publish(
        args.out / "summary.json",
        (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(),
        allow_identical=True,
    )


if __name__ == "__main__":
    main()
