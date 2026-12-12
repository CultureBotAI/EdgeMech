"""Project the dated #321 BacDive residual to record-version DOIs, 2026-12-12.

Use the frozen September release, native catalogue, the 20,574-field and 361-item
replays, the dated 765 census and v10 citation roster. Write private TSV and JSON.
Each row retains its occurrence identity, exclusion reason and native source scope.
"""

import argparse
import csv
import gzip
import io
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import (
    pinned,
    select_physical,
    version_identity,
)
from count_catalogue_classification_owners_20261211 import CONTROL
from count_catalogue_classification_owners_20261211 import run as classify_catalogue
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records, require

CATALOGUE = "catalogue-level-one-source-ownership-20261211"
DIAGNOSTIC = "released-doi-retained-diagnostic-361-20261211/full.json"
DIAGNOSTIC_PIN = "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0"
CENSUS = "task155-census-274-20261212/handoff/exact-765.tsv"
CENSUS_PIN = "7d69bb0461936a797d66ad92a35cd13fe3bd3ea5ef2cc382a87e59106b816850"
ROSTER = "portable-journal-issue-v10-20261212/doi-lookup-v10.tsv.gz"
ROSTER_PIN = "e48896764b568d279ef463f1a1327894d3f54e175c5b0d6d3de189a6ff4bde64"
PILOT_PIN = "1e95e4e9850aac323cb7024421f2d811c81589fee2f98a5dd8bb5965b8edf22b"
FULL_PIN = "f2101257a20ea6871f544cf05e78c84d195aa9fadfd32088411cc7dd0fc53b57"
PROJECTION_PILOT_PIN = "fb0d4d529f90fec960c186d61a2aaa79ea52d9c3cac5b88897228d06e4c84b0a"
VERSION_CONTROL_PIN = "cc4de102a6bec13c84f1538fd0bb90171550faaa82e1ad4a25fc1ae90e116535"
FIELDS = (
    "ordinal",
    "occurrence_id",
    "release_row_sha256",
    "disposition",
    "bacdive_record_id",
    "raw_record_pointer",
    "record_version_doi",
    "encoded_date_and_revision",
    "v10_citation_key_match",
    "census765_role",
)


def measure(root, repo, pilot):
    catalogue = {}
    actual = classify_catalogue(root, repo, pilot, settled_rows=catalogue)
    filename, pin = ("pilot-final.json", PILOT_PIN) if pilot else ("full-final.json", FULL_PIN)
    expected = pinned(root / CATALOGUE / filename, pin)
    require(
        encoded(actual) == expected, "Catalogue count, evidence or ordered membership hash differs"
    )
    require(
        len(catalogue) == actual["newly_mapped_in_predecessor_residual"],
        "Catalogue member count differs",
    )

    physical = {}
    select_physical(
        root,
        repo / "data/merged/20260929/merged-kg_edges.tsv",
        pilot,
        CONTROL,
        physical_rows=physical,
    )
    source_rows = json.loads(pinned(root / DIAGNOSTIC, DIAGNOSTIC_PIN))["rows"]
    separate = {r["ordinal"]: r["row_sha256"] for r in source_rows}
    require(len(source_rows) == len(separate) == 361, "Distinct diagnostic originals differ")
    require(
        all(physical[n] == identity for n, identity in catalogue.items()),
        "Catalogue release tuple or record ID differs",
    )
    require(not catalogue.keys() & separate.keys(), "Subtracted cohorts overlap")
    if not pilot:
        require(
            all(physical[n][1] == sha for n, sha in separate.items()),
            "Diagnostic release tuple differs",
        )

    census = {
        int(n): (urn, sha, role)
        for n, urn, sha, role in csv.reader(
            pinned(root / CENSUS, CENSUS_PIN).decode().splitlines(), delimiter="\t"
        )
    }
    roster_rows = gzip.decompress(pinned(root / ROSTER, ROSTER_PIN)).decode().splitlines()
    roster = {r["doi"] for r in csv.DictReader(roster_rows, delimiter="\t")}
    require(len(census) == 765 and len(roster) == 85133, "Dated comparison scope differs")
    wanted = {rid for _, _, rid in physical.values()}
    versions = {}
    for index, record in iter_records(repo / "data/raw/bacdive_strains.json"):
        general = record["General"]
        rid = general["BacDive-ID"]
        if rid in wanted:
            require(rid not in versions, "Multiple raw records for one selected ID")
            value = general.get("doi")
            status, revision = version_identity(rid, value)
            require(status == "same_record_version_doi", "Unexpected native version identity")
            versions[rid] = (f"/{index}", value, revision)

    table, summary = project_rows(physical, catalogue, separate, census, roster, versions)
    if not pilot:
        prior = json.loads(
            pinned(
                root / "residual-version-doi-identity-20261211/pilot-final.json",
                VERSION_CONTROL_PIN,
            )
        )["control"]
        first = next(
            csv.DictReader(io.TextIOWrapper(io.BytesIO(table), encoding="utf-8"), delimiter="\t")
        )
        require(
            first["ordinal"] == str(prior["ordinal"])
            and first["occurrence_id"] == prior["occurrence_id"]
            and first["release_row_sha256"] == prior["row_sha256"]
            and first["bacdive_record_id"] == str(prior["record_id"])
            and first["raw_record_pointer"] + "/General/doi" == prior["field_pointer"]
            and first["record_version_doi"] == prior["raw_doi"]
            and first["disposition"] == "residual",
            "Independent retained record-version control differs",
        )
        require(
            summary["dispositions"]
            == {"catalogue_field": 20574, "numbered_item": 361, "residual": 251883}
            and summary["residual_occurrences_by_revision"]["absent_raw_record"] == 1171
            and summary["residual_absent_raw_record_ids"] == 769,
            "Successor partition differs from the dated predecessor",
        )
    return table, summary


def project_rows(physical, catalogue, separate, census, roster, versions):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(FIELDS)
    dispositions = Counter()
    census_counts = Counter()
    residual_versions = defaultdict(set)
    revision_occurrences = Counter()
    absent = set()
    roster_overlaps = set()
    control_row = None
    for n, (urn, sha, rid) in sorted(physical.items()):
        source = "residual"
        if n in catalogue:
            source = "catalogue_field"
        elif n in separate:
            source = "numbered_item"
        dispositions[source] += 1
        pointer, value, revision = versions.get(rid, ("", "", ""))
        key_matches = bool(value and value.lower() in roster)
        census_role = ""
        if n in census:
            require(census[n][:2] == (urn, sha), "Dated census tuple differs")
            census_role = census[n][2]
            census_counts[source] += 1
        row = (n, urn, sha, source, rid, pointer, value, revision, int(key_matches), census_role)
        writer.writerow(row)
        if n == CONTROL:
            control_row = dict(zip(FIELDS, row, strict=True))
        if source == "residual":
            revision_occurrences[revision or "absent_raw_record"] += 1
            if value:
                residual_versions[revision].add(value.lower())
                if key_matches:
                    roster_overlaps.add(value.lower())
            else:
                absent.add(rid)
    require(
        control_row is not None
        and control_row["disposition"] == "catalogue_field"
        and control_row["record_version_doi"],
        "Control requires its field and native DOI",
    )
    tabular = stream.getvalue().encode()
    summary = dict(
        control=control_row,
        physical_originals=len(physical),
        dispositions=dispositions,
        residual_occurrences_by_revision=revision_occurrences,
        residual_distinct_version_dois_by_revision={
            k: len(v) for k, v in residual_versions.items()
        },
        residual_absent_raw_record_ids=len(absent),
        census765_by_disposition=census_counts,
        distinct_residual_version_dois_in_v10=sorted(roster_overlaps),
        uncompressed_table_sha256=digest(tabular),
        source_scope="Native General/doi on the linked catalogue record",
        added_field_bindings=0,
        added_assessments=0,
    )
    return tabular, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    previous = None
    if args.verified_pilot:
        previous = json.loads(pinned(args.verified_pilot / "summary.json", PROJECTION_PILOT_PIN))
        raw = gzip.decompress((args.verified_pilot / "originals.tsv.gz").read_bytes())
        require(
            previous["physical_originals"] == 1
            and previous["dispositions"] == {"catalogue_field": 1}
            and digest(raw) == previous["uncompressed_table_sha256"],
            "Pilot files differ",
        )
        pilot_rows = list(csv.DictReader(raw.decode().splitlines(), delimiter="\t"))
        require(
            len(pilot_rows) == 1
            and pilot_rows[0] == {k: str(v) for k, v in previous["control"].items()},
            "Pilot table and control disagree",
        )
    table, report = measure(args.root, args.repo, args.pilot)
    if previous:
        require(report["control"] == previous["control"], "Control changed during full replay")
    save_once(args.out / "originals.tsv.gz", gzip.compress(table, mtime=0))
    save_once(args.out / "summary.json", encoded(report))


if __name__ == "__main__":
    main()
