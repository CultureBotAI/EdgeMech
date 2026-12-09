"""Independently compare versioned GTDB assembly and strain identifiers for residual source rows.

EdgeMech, 2026-12-09. Inputs are an authenticated residual inventory, native CSV, original
BacDive JSON, two September raw guards and both GTDB metadata archives. Only identifier
fields are retained. The private receipt awards no DOI assignment or scientific credit.
"""

import argparse
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from lookup_release_bacdive_citations_20261209 import checked
from plan_microbedecoder_assembly_locators_20261209 import CSV_SHA
from prepare_bacdive_citation_20261208 import digest, encoded
from supplement_assembly_citation_routes_20261209 import save_verified_private
from verify_assembly_citation_correction_20261209 import require
from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

INPUTS = {
    "canary": "38c9d2016e3da2c6579a630f09fb1b81e6c2d384b2f34876af05f2445aa3bcf4",
    "full": "2356a9bb09545bd8d575f01d1c9d0970e8df291f811793ff4fce588f8d6b7023",
}
GTDB = {
    "bac120_metadata.tsv.gz": "1650d3164666e5839c20ee15d82511909a5bbd5269035a7b564b9048dd777893",
    "ar53_metadata.tsv.gz": "d6ddc0f95d269a6e31af8329e0c3c2af0d90d5dad48f5b3e9d820f340951d8c3",
}
GUARDS = {
    "raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
    "raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6",
}
COLUMNS = (
    "accession",
    "ncbi_genbank_assembly_accession",
    "ncbi_strain_identifiers",
    "ncbi_biosample",
)
VERSIONED = re.compile(r"GC[AF]_[0-9]{9}\.[1-9][0-9]*")
MISSING = {"", "na", "n/a", "none", "not applicable", "not provided", "missing", "-"}


def accession(value):
    """Strip a valid GTDB source prefix only; numbers and versions are otherwise literal."""
    if value.startswith(("GB_", "RS_")):
        prefix, value = value[:3], value[3:]
        if (prefix == "GB_") != value.startswith("GCA_"):
            return None
    return value if VERSIONED.fullmatch(value) else None


def tokens(value, separator):
    if not isinstance(value, str):
        return set()
    parts = {part.strip() for part in value.split(separator)}
    return {part for part in parts if part.lower() not in MISSING}


def bound_native(path, rows):
    selected = {r["native_row"]: r for r in rows}
    require(len(selected) == len(rows), "Duplicate original source row")
    found = set()
    with io.TextIOWrapper(
        io.BytesIO(checked(path, CSV_SHA)), encoding="utf-8", errors="surrogateescape", newline=""
    ) as stream:
        for n, record in enumerate(csv.DictReader(stream), 1):
            if n not in selected:
                continue
            r = selected[n]
            for column, key in (
                ("GTDB_ID", "native_assembly_cell"),
                ("Strain", "native_strain_cell"),
                ("BacDive_ID", "native_bacdive_id"),
                ("LPSN_ID", "native_lpsn"),
            ):
                require(record[column] == r[key], f"Native row {n} column {column} disagrees")
            found.add(n)
    require(found == selected.keys(), "Missing native row")


def raw_identities(path, ids):
    found = {}
    for i, record in iter_records(path):
        if i not in ids:
            continue
        require(record["General"]["BacDive-ID"] == ids[i], "Wrong BacDive candidate")
        deposits = {ptr: sorted(tokens(value, ",")) for ptr, value, _ in raw_accessions(record, i)}
        designations = {
            ptr + "/strain designation": sorted(tokens(obj["strain designation"], ","))
            for ptr, obj in nested_entries(record, "Name and taxonomic classification", f"/{i}")
            if isinstance(obj.get("strain designation"), str)
        }
        found[i] = {
            "raw_index": i,
            "bacdive_id": ids[i],
            "deposits": deposits,
            "designations": designations,
        }
    require(found.keys() == ids.keys(), "Missing BacDive record")
    return found


def metadata(directory, guards, wanted):
    """Parse authenticated compressed bytes, storing identifier columns for matching rows only."""
    for filename, sha in GUARDS.items():
        scientific = json.loads(checked(guards / filename, sha))["scientific"]
        for name, expected in GTDB.items():
            require(
                scientific["gtdb/" + name]["sha256"] == expected, "Historical raw guard disagrees"
            )
    by_assembly = defaultdict(list)
    counts = {}
    for name, sha in GTDB.items():
        with gzip.open(
            io.BytesIO(checked(directory / name, sha)), "rt", encoding="utf-8", newline=""
        ) as stream:
            reader = csv.reader(stream, delimiter="\t")
            header = next(reader)
            indices = [header.index(col) for col in COLUMNS]
            require(len(set(header)) == len(header), "Duplicate GTDB metadata column")
            count = 0
            for count, cells in enumerate(reader, 1):
                require(len(cells) == len(header), "Malformed GTDB metadata row")
                primary, genbank = (cells[i] for i in indices[:2])
                primary_accession = accession(primary)
                genbank_accession = accession(genbank) if genbank.startswith("GCA_") else None
                hits = wanted.intersection({primary_accession, genbank_accession})
                if hits:
                    row = dict(zip(COLUMNS, [cells[i] for i in indices], strict=True))
                    row.update(source=name, data_ordinal=count)
                    for identifier in hits:
                        by_assembly[identifier].append(row)
        counts[name] = count
    return by_assembly, counts


def project(r, raw, by_assembly):
    native = accession(r["native_assembly_cell"])
    release = accession(r["assembly"])
    require(release is not None, "Released assembly lacks a complete accession and version")
    hits = by_assembly.get(release, [])
    native_hits = by_assembly.get(native, [])
    pair_rows = [row for row in hits if row in native_hits]
    if not native:
        assembly_status = "invalid_native_accession"
    elif not hits:
        assembly_status = "release_absent"
    elif len(hits) != 1 or len(native_hits) > 1:
        assembly_status = "ambiguous_metadata_rows"
    elif not pair_rows:
        assembly_status = "native_and_release_not_on_same_metadata_row"
    elif native == release:
        assembly_status = "same_literal_versioned_accession"
    elif (
        {native[:3], release[:3]} == {"GCF", "GCA"}
        and accession(pair_rows[0]["accession"])
        in {v for v in (native, release) if v.startswith("GCF_")}
        and pair_rows[0]["ncbi_genbank_assembly_accession"]
        in {v for v in (native, release) if v.startswith("GCA_")}
    ):
        assembly_status = "paired_versions_on_same_metadata_row"
    else:
        assembly_status = "not_an_explicit_genbank_refseq_pair"

    raw_matches = []
    for candidate in r["raw_record_candidates"]:
        i = candidate["raw_index"]
        owner = raw[i]
        require(str(owner["bacdive_id"]) == r["native_bacdive_id"], "Reported raw owner differs")
        native_tokens = tokens(r["native_strain_cell"], ";")
        raw_deposits = {v for values in owner["deposits"].values() for v in values}
        raw_names = {v for values in owner["designations"].values() for v in values}
        require(
            sorted(native_tokens & raw_deposits) == candidate["shared_deposit_tokens"]
            and sorted(native_tokens & raw_names) == candidate["shared_designation_tokens"],
            "Original native-to-BacDive projection disagrees",
        )
        for row in pair_rows:
            gtdb = tokens(row["ncbi_strain_identifiers"], ";")
            raw_matches.append(
                {
                    "raw_index": i,
                    "bacdive_id": owner["bacdive_id"],
                    "metadata_row": [row["source"], row["data_ordinal"]],
                    "native_and_gtdb": sorted(native_tokens & gtdb),
                    "raw_deposit_and_gtdb": sorted(raw_deposits & gtdb),
                    "raw_designation_and_gtdb": sorted(raw_names & gtdb),
                    "three_source_deposits": sorted(native_tokens & raw_deposits & gtdb),
                    "three_source_designations": sorted(native_tokens & raw_names & gtdb),
                }
            )
    if r["held_in_join_policy"]:
        strain_status = "existing_policy_hold"
    elif not r["raw_record_candidates"]:
        strain_status = "no_raw_record_owner"
    elif len(r["raw_record_candidates"]) != 1:
        strain_status = "ambiguous_raw_owner"
    elif assembly_status not in {
        "paired_versions_on_same_metadata_row",
        "same_literal_versioned_accession",
    }:
        strain_status = "assembly_unresolved"
    else:
        (match,) = raw_matches
        if match["three_source_deposits"]:
            strain_status = "literal_deposit_in_all_three"
        elif match["three_source_designations"]:
            strain_status = "designation_only_in_all_three"
        elif match["native_and_gtdb"] and match["raw_deposit_and_gtdb"]:
            strain_status = "different_gtdb_tokens_bind_native_and_deposit"
        else:
            strain_status = "no_confirming_three_source_token"
    return {
        "ordinal": r["ordinal"],
        "occurrence_id": r["occurrence_id"],
        "row_sha256": r["row_sha256"],
        "native_row": r["native_row"],
        "native_versioned_assembly": native,
        "release_assembly": release,
        "reported_bacdive_id": r["native_bacdive_id"],
        "native_strain_cell": r["native_strain_cell"],
        "native_lpsn": r["native_lpsn"],
        "released_lpsn": r["released_lpsn"],
        "existing_gss_disposition": r["gss_route"],
        "assembly_status": assembly_status,
        "strain_status": strain_status,
        "release_metadata_hits": hits,
        "native_metadata_hits": native_hits,
        "raw_indices_checked": [c["raw_index"] for c in r["raw_record_candidates"]],
        "token_comparisons": raw_matches,
    }


def run(args):
    original = json.loads(checked(args.inventory, INPUTS[args.phase]))
    rows = original["occurrences"]
    require(
        original["phase"] == args.phase and original["native_csv_sha256"] == CSV_SHA,
        "Inventory differs",
    )
    require(len(rows) == (1 if args.phase == "canary" else 185), "Unexpected population")
    require(
        len({r["ordinal"] for r in rows}) == len({r["occurrence_id"] for r in rows}) == len(rows),
        "Duplicate original occurrence",
    )
    bound_native(args.native, rows)
    selected_records = {r["raw_index"]: r["bacdive_id"] for r in original["raw_records"]}
    owners = raw_identities(args.raw, selected_records)
    wanted = {accession(r[key]) for r in rows for key in ("native_assembly_cell", "assembly")} - {
        None
    }
    by_assembly, counts = metadata(args.gtdb, args.guards, wanted)
    projected = [project(r, owners, by_assembly) for r in rows]
    return dict(
        format="edgemech-residual-gtdb-strain-identifiers/v1",
        phase=args.phase,
        input_inventory_sha256=INPUTS[args.phase],
        raw_bacdive_sha256=original["raw_sha256"],
        native_csv_sha256=CSV_SHA,
        gtdb_metadata_sha256=GTDB,
        raw_guard_sha256=GUARDS,
        metadata_rows=counts,
        raw_record_owners=list(owners.values()),
        occurrences=projected,
        assembly_status_counts=dict(Counter(r["assembly_status"] for r in projected)),
        strain_status_counts=dict(Counter(r["strain_status"] for r in projected)),
        new_citation_assignments=0,
        scientific_credit=0,
        calibration_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inventory", "native", "raw", "guards", "gtdb", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--phase", choices=tuple(INPUTS), required=True)
    options = parser.parse_args()
    data = encoded(run(options))
    save_verified_private(options.out, data)
    print(digest(data))
