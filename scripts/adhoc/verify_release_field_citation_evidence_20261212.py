"""Verify a release DOI index against the native DOI catalogue and frozen physical rows.

EdgeMech #321, 2026-12-12. Read private pilot/full SQLite and frozen inputs.
Write an independent JSON receipt beside the index. All paths are local.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode
from bacdive_private_report_20261210 import publish
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE
from verify_bacdive_med_completeness_20261210 import require

CONTROL = 3063521
RAW = "doi-full.sqlite"
LEDGER = "task171-census-284-20261212/handoff/exact-775.tsv"
HISTORICAL = "historical-bacdive-release-field-772-20261212/matching-numbered-references.tsv"
LATER = "released-doi-retained-diagnostic-361-20261211/full.json"
PARTIAL = "partial-field-citation-positions-4308-20261211/partial-positions.jsonl"
INPUTS = {
    RAW: "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8",
    LEDGER: "8adea817f0e26c2edc3c4f51ca27df10f4daa4ad81af2c667c3366fadb1d0d2d",
    HISTORICAL: "99273c314aa1b751b599cf843374eeea7ec93726eaff8e118ca29471d47f3240",
    LATER: "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0",
    PARTIAL: "276460337a5ddd1275cd21f4a4a6e36881b556bcd601c863295faf3b1d2966da",
}
ROSTER_PINS = {
    "pilot": "5731445d8e12a021051b3cf09e6596cab8196f7a51654d963bea4aaa492e7ef1",
    "full": "32e116992d0de6958daa494dfc266254e5e3adb1536046a7cb12246c7cd07e58",
}
DISPOSITIONS = "ea6ffb2e4ac013a803c8374290443b3370c10db238dd21b171b4f4bc5a107ce5"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def listed_fields(db):
    """Return only numbered DOI fields. The native catalogue omits DOI-less items."""
    @lru_cache(maxsize=256)
    def for_record(record_pointer):
        result = defaultdict(set)
        for item, ref, doi, field in db.execute(
            "SELECT reference_pointer,reference_id,normalized_doi,pointer FROM doi_occurrences "
            "WHERE record_index=? AND role='reference_doi'", (int(record_pointer[1:]),)
        ):
            result[item, ref, doi].add(field)
        return result

    return for_record


def check_positions(row, native):
    positions, matches, witnesses = [], [], set()
    for candidate in json.loads(row["candidates"]):
        position = candidate["position"]
        positions.append(position)
        matched = False
        for binding in candidate["bindings"]:
            items = binding["candidate_items"]
            ref = binding["reference_id"]
            require(all(item.split("/Reference")[0] == row["record_pointer"] for item in items),
                    f"Cross-record pointer on original {row['ordinal']}")
            fields = native.get((items[0], ref, row["doi"]), set()) if len(items) == 1 else set()
            require(sorted(fields) == sorted(binding["matching_doi_fields"]),
                    f"Native DOI field differs on original {row['ordinal']}")
            if fields:
                matched = True
                witnesses.add((ref, items[0]))
        if matched:
            matches.append(position)
    return positions, matches, witnesses


def check_later(row, source, native):
    owner = json.loads(row["later_raw_owner"])
    for name in ("numbered_reference_id", "numbered_doi_pointer", "owner_pointer_sha256",
                 "producer_row_sha256", "retained_diagnostic_row_sha256"):
        require(owner[name] == source[name], f"Later raw owner differs on {row['ordinal']}")
    key = owner["numbered_item_pointer"], str(owner["numbered_reference_id"]), row["doi"]
    require(row["doi"] == source["doi"] and row["row_sha256"] == source["row_sha256"]
            and owner["status"] == "exact_raw_item_and_immediate_numbered_doi"
            and owner["numbered_doi_pointer"] in native.get(key, ()), "Later native DOI differs")


def verify(root, folder, phase):
    roster = f"released-doi-occurrence-roster-20261211/{phase}/originals.tsv.gz"
    pins = dict(INPUTS) if phase == "full" else {RAW: INPUTS[RAW]}
    pins[roster] = ROSTER_PINS[phase]
    for name, pin in pins.items():
        require(sha256(root / name) == pin, f"Input digest differs for {name}")
    cases, historical, later = {}, {}, {}
    if phase == "full":
        for ordinal, occ, row_hash, role in csv.reader((root / LEDGER).read_text().splitlines(), delimiter="\t"):
            cases[int(ordinal)] = (occ, row_hash, role)
        for ordinal, doi, ref, pointer in csv.reader((root / HISTORICAL).read_text().splitlines(), delimiter="\t"):
            historical[int(ordinal)] = (doi, ref, pointer)
        later = {e["ordinal"]: e for e in json.loads((root / LATER).read_bytes())["rows"]}
        require((len(cases), len(historical), len(later)) == (775, 27, 361), "Input cardinality differs")

    categories, case_roles, case_status = Counter(), Counter(), Counter()
    digest, partial = hashlib.sha256(), hashlib.sha256()
    historical_seen, later_seen, keys = set(), set(), set()
    control = None
    index_path = folder / (phase + ".sqlite")
    with closing(readonly(index_path)) as db, closing(readonly(root / RAW)) as raw:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite integrity failure")
        db.row_factory = sqlite3.Row
        native_fields = listed_fields(raw)
        with gzip.open(root / roster, "rt") as stream:
            rows = csv.DictReader(stream, delimiter="\t")
            for physical, row in zip(rows, db.execute("SELECT * FROM originals ORDER BY ordinal"), strict=True):
                n, doi, row_hash = row["ordinal"], row["doi"], row["row_sha256"]
                expected = (int(physical["ordinal"]), physical["doi"], physical["row_sha256"], physical["predicate"])
                occ = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv",
                                    member_sha256=MEMBER, row_number=n, row_sha256=row_hash)
                require((n, doi, row_hash, row["predicate"]) == expected and row["occurrence_id"] == occ,
                        f"Release identity differs on {n}")
                native = native_fields(row["record_pointer"])
                positions, matches, witnesses = check_positions(row, native)
                if n in later:
                    require(not positions, "Unexpected mapped positions on a later raw owner")
                    check_later(row, later[n], native)
                    later_seen.add(n)
                    status = "outside_physically_mapped_population"
                else:
                    require(row["later_raw_owner"] is None, f"Unexpected later owner on {n}")
                    if not positions:
                        status = "unresolved_source_position"
                    elif not matches:
                        raise ValueError(f"No native field matches a mapped candidate on {n}")
                    elif len(positions) == 1:
                        status = "matched_unique_position"
                    elif len(matches) == len(positions):
                        status = "matched_all_alternative_positions"
                    else:
                        status = "matched_some_alternative_positions"
                        partial.update(encode(dict(ordinal=n, row_sha256=row_hash, doi=doi,
                                                   candidate_positions=positions, doi_matched_positions=matches)))
                require(row["map_status"] == status, f"Native match classification differs on {n}")
                if n in historical:
                    work, ref, item = historical[n]
                    require(doi == work and (ref, item) in witnesses, f"Historical witness differs on {n}")
                    historical_seen.add(n)
                if n in cases:
                    case_occ, case_hash, role = cases[n]
                    require((occ, row_hash) == (case_occ, case_hash), f"Census identity differs on {n}")
                    case_roles[role] += 1
                    case_status[status] += 1
                if n == CONTROL:
                    require(matches == [[4, 0, 3]] and witnesses == {("32480", "/10001/Reference/3")}
                            and doi == "10.1128/msphere.00237-17", "Known control differs")
                    control = dict(ordinal=n, occurrence_id=occ, row_sha256=row_hash, doi=doi,
                                   record_pointer=row["record_pointer"], candidates=json.loads(row["candidates"]))
                categories[status] += 1
                keys.add(doi)
                digest.update(encode([n, row_hash, doi, status]))
    require(control is not None, "Control is missing")
    if phase == "full":
        prior = json.loads((folder / "independent-pilot.json").read_bytes())
        require(prior["control"] == control and prior["index_sha256"] == sha256(folder / "pilot.sqlite"),
                "Published control differs")
        require(digest.hexdigest() == DISPOSITIONS and partial.hexdigest() == pins[PARTIAL]
                and later_seen == later.keys() and historical_seen == historical.keys(), "Population differs")
    return dict(phase=phase, inputs=pins, index_sha256=sha256(index_path), control=control,
                originals=categories.total(), distinct_dois=len(keys), statuses=categories,
                ordered_disposition_sha256=digest.hexdigest(), historical_controls=len(historical_seen),
                later_native_owners=len(later_seen), census_overlap_roles=case_roles, census_overlap_status=case_status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="Private directory containing SQLite outputs")
    args = parser.parse_args()
    receipt = verify(args.root, args.out, args.phase)
    publish(args.out / f"independent-{args.phase}.json", encode(receipt), allow_identical=True)
