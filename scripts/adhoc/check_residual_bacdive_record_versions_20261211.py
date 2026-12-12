"""Compare remaining September release record URLs with native General/doi, 2026-12-11.

For #321. Inputs: the pinned residual table and census under --root, the September
release TSV and raw BacDive JSON. Print one pilot or private aggregate metadata.
Run --pilot, reopen the saved JSON, then use --verified-pilot for the full pass.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

RESIDUAL = "327e17158bf80fd9bcff4678abee506b819717b2d641019af4827f1b672988c7"
CENSUS = "260561f4a6f621b7ceb40518ae57bc9813ea932adc4b6355f91c7c32f330c2de"
EDGES = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
CONTROL = 7853
PILOT_SHA = "cc4de102a6bec13c84f1538fd0bb90171550faaa82e1ad4a25fc1ae90e116535"
RECORD_URL = re.compile(rb"https://bacdive\.dsmz\.de/strain/([1-9][0-9]*)")
VERSION = re.compile(r"10\.13145/bacdive([1-9][0-9]*)\.([0-9]{8})\.([0-9]+(?:\.[0-9]+)?)", re.I)


def pinned(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, f"Input digest differs: {path.name}")
    return raw


def version_identity(record_id, value):
    if not isinstance(value, str) or not value:
        return "missing_or_nonscalar_version_doi", None
    match = VERSION.fullmatch(value)
    if not match:
        return "unrecognized_version_doi", None
    doi_id, stamp, revision = match.groups()
    if int(doi_id) != record_id:
        return "different_embedded_record_id", None
    try:
        parsed = date.fromisoformat(f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}")
    except ValueError:
        return "invalid_encoded_date", None
    return "same_record_version_doi", f"{parsed.isoformat()} / {revision}"


def select_physical(root, path, pilot, control_ordinal, *, physical_rows=None):
    table = root / "bacdive-residual-record-role-depth-20261211/physical-record-roles.tsv.gz"
    census_path = root / "task111-census-243-20261211/handoff/exact-734.tsv"
    census = {int(n): (oid, sha, role) for n, oid, sha, role in
              csv.reader(pinned(census_path, CENSUS).decode().splitlines(), delimiter="\t")}
    selected = {}
    with gzip.open(io.BytesIO(pinned(table, RESIDUAL)), "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            n = int(row["row_number"])
            if not pilot or n == control_ordinal:
                selected[n] = (row["occurrence_id"], row["row_sha256"])
    require(len(selected) == (1 if pilot else 272818), "Unexpected residual selection")
    hasher = hashlib.sha256()
    grouped = Counter()
    overlap = Counter()
    control = None
    with path.open("rb") as fh:
        header = fh.readline()
        hasher.update(header)
        names = header.rstrip(b"\r\n").split(b"\t")
        where = names.index(b"publications")
        primary = names.index(b"primary_knowledge_source")
        for n, raw in enumerate(fh, 1):
            hasher.update(raw)
            if n not in selected:
                continue
            oid, sha = selected.pop(n)
            cells = raw.rstrip(b"\r\n").split(b"\t")
            require(hashlib.sha256(raw).hexdigest() == sha and cells[primary] == b"infores:bacdive",
                    "Residual physical row differs")
            ids = {int(m[1]) for token in cells[where].split(b"|")
                   if (m := RECORD_URL.fullmatch(token.strip()))}
            require(len(ids) == 1, "Missing or ambiguous literal publication record locator")
            rid = ids.pop()
            if physical_rows is not None:
                physical_rows[n] = (oid, sha, rid)
            grouped[rid] += 1
            if n in census:
                require(census[n][:2] == (oid, sha), "Census physical identity differs")
                overlap[rid] += 1
            if n == control_ordinal:
                control = {"ordinal": n, "occurrence_id": oid, "row_sha256": sha,
                           "record_id": rid, "publication_cell": cells[where].decode(),
                           "census_role": census[n][2] if n in census else None}
    require(hasher.hexdigest() == EDGES and not selected and control is not None, "Release differs")
    return grouped, overlap, control


def measure(root, edges, raw, pilot, control_ordinal):
    grouped, overlap, control = select_physical(root, edges, pilot, control_ordinal)
    matches = defaultdict(list)
    for index, record in iter_records(raw):
        general = record["General"]
        rid = general["BacDive-ID"]
        if rid in grouped:
            matches[rid].append((index, general.get("doi")))
    statuses, dates = defaultdict(Counter), defaultdict(Counter)
    matched = set()
    for rid, weight in grouped.items():
        records = matches.get(rid, [])
        version = None
        if len(records) == 1:
            index, value = records[0]
            status, version = version_identity(rid, value)
            if status == "same_record_version_doi":
                matched.add(value.lower())
        else:
            status = "duplicate_raw_records" if records else "missing_raw_record"
        for counts in (statuses[status], dates[version]) if version else (statuses[status],):
            counts.update(record_ids=1, physical_originals=weight, census_originals=overlap[rid])
        if rid == control["record_id"]:
            require(len(records) == 1, "Control record unresolved")
            control.update(status=status, field_pointer=f"/{index}/General/doi", raw_doi=value,
                           native_id_pointer=f"/{index}/General/BacDive-ID")
    return {"control": control, "status": statuses, "encoded_date_and_revision": dates,
            "distinct_same_id_version_dois": len(matched), "native_json_sha256": RAW_SHA,
            "release_member_sha256": EDGES, "residual_table_sha256": RESIDUAL,
            "census_734_sha256": CENSUS, "new_predicate_positions": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "edges", "raw"):
        parser.add_argument("--" + arg, required=True, type=Path)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--pilot", action="store_true")
    kind.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--pilot-ordinal", type=int, default=CONTROL,
                        help="Inspect one other residual original in single-unit mode")
    args = parser.parse_args()
    if args.verified_pilot and args.pilot_ordinal != CONTROL:
        parser.error("Use --pilot for a supplementary single-unit check")
    original = json.loads(pinned(args.verified_pilot, PILOT_SHA)) if args.verified_pilot else None
    result = measure(args.root, args.edges, args.raw, args.pilot, args.pilot_ordinal)
    if original is not None:
        require(original["control"] == result["control"], "Reopened physical/native control differs")
    print(json.dumps(result, sort_keys=True, indent=2))
