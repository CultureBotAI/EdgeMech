"""Compare strain identifiers for Barberán-citing release records, EdgeMech #321, 2026-12-12.

Read the private release index, census, strain catalogue and Figshare v3. Write
one private JSON receipt with per-record identity and row locators. No trait values.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from match_compact_type_deposits_20261209 import CompactCompilation
from match_ijsem_shape_source_rows_20261209 import COMPILATION, DATASET_SHA, exact
from prepare_bacdive_citation_20261208 import encoded, save_once
from trace_compilation_gram_dois_20261210 import identity, private_bytes, raw_identities
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, require

DATASET = "gram-opposition-field-references-20261210/IJSEM_pheno_db_v1.0.txt"
INDEX = "release-field-citation-evidence-20261212/full.sqlite"
GROUPS = "source-predicate-coverage-775-20261212/full.json"
CENSUS = "task171-census-284-20261212/handoff/exact-775.tsv"
CAT = "doi-full.sqlite"
CONTROL_SOURCE = "singulisphaera-motility-3221198-20261211/neutral/FIELD-CITATIONS.json"
CONTROL_TABLE = "singulisphaera-motility-3221198-20261211/neutral/COMPILATION-ROW.tsv"
STOCK = "library-bacdive-availability-0600-20261212/m5-full.json"
LATEST = "library-bacdive-availability-0800-20261212/HOST-COMPARISON.json"
PINS = {
    DATASET: DATASET_SHA, INDEX: "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030",
    GROUPS: "23b9a6476eaa9c544f068681f1d069deb4731bdc7fc9b1b546a7ec359f9e05ce",
    CENSUS: "8adea817f0e26c2edc3c4f51ca27df10f4daa4ad81af2c667c3366fadb1d0d2d",
    CAT: "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8",
    CONTROL_SOURCE: "a0c2c8821c8ed4a37ec1d6ccba2db25bd2638c8f65c0026fc72b18664277ec09",
    CONTROL_TABLE: "90a86f707f0bf94e8308baf068fa19e29228bc93e34582f5fadc691d4e170f74",
    STOCK: "ac55675ff78bd9e60ebf332c37d01a2a5810cb4284ccf368ab3b21c7e147e9d4",
    LATEST: "7968557750b97f60bffa566ef38f096fb2842aed7f5cda9b59b89c5d5c145564",
}
FIELDS = ("Genus name", "species name", "strain name", "culture collection codes", "article doi")
CONTROL_INDEX = 11817
PILOT_SHA = "3bede6f3c8c615f68ea0b0236dcfab4500e335a5ede618c40e9e746ed6db5db0"


def pinned(root, name):
    data = private_bytes(root / name)
    require(hashlib.sha256(data).hexdigest() == PINS[name], f"Unexpected bytes for {name}")
    return data


def db_image(root, name):
    db = sqlite3.connect(":memory:")
    try:
        db.deserialize(pinned(root, name))
        db.execute("PRAGMA query_only=ON")
    except Exception:
        db.close()
        raise
    return db


def membership(root, enrolled):
    groups = {g["predicate"] for g in json.loads(pinned(root, GROUPS))["groups"]
              if g["source"] == "infores:bacdive" and g["authored"] == 0}
    counts = Counter()
    fingerprint = hashlib.sha256()
    with closing(db_image(root, INDEX)) as db:
        for ordinal, occ, sha, predicate, pointer in db.execute(
            "SELECT ordinal,occurrence_id,row_sha256,predicate,record_pointer FROM originals "
            "WHERE doi=? AND map_status='matched_unique_position' ORDER BY ordinal", (COMPILATION,)
        ):
            if ordinal in enrolled or predicate not in groups:
                continue
            require(re.fullmatch(r"/(0|[1-9][0-9]*)", pointer), "Invalid source record")
            counts[int(pointer[1:])] += 1
            fingerprint.update(encoded([ordinal, occ, sha, predicate, pointer]))
    require((counts.total(), len(counts)) == (40778, 3818), "Unexpected qualified population")
    return counts, fingerprint.hexdigest()


def stock(root):
    prior = json.loads(pinned(root, STOCK))
    current = json.loads(pinned(root, LATEST))
    objects = json.dumps(prior["objects"], ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    require(hashlib.sha256(objects.encode()).hexdigest() == current["m5"]["ordered_objects_jq_cS_lf_sha256"]
            and current["roster_sha256"] == prior["roster_sha256"], "M5 prior source differs")
    require(any(COMPILATION in o["matching_dois"] and o["kind"] in {"fulltext", "pdf"}
                and o["state"] == "verified_local_bytes" and o["size_bytes"] > 0 for o in prior["objects"]),
            "Missing compilation body")


def record_result(table, taxon_index, index, bacdive, count, source, owners, aliases):
    state, candidates, witness = identity(table, source, owners, aliases)
    names = source["raw_identity"]
    name = exact(names[0]["species"]) if len(names) == 1 else ""
    same_taxon = sorted(taxon_index.get(name, ())) if name else []
    number = witness["dataset_row"] if witness is not None else None
    if number is not None:
        require(state in {"literal_identity", "qualified_compact_identity"} and number in same_taxon
                and [c["data_row"] for c in candidates] == [number], "Unsupported source identity")
        grade = "strain_supported"
    elif same_taxon or candidates or len(names) != 1:
        grade = "needs_adjudication"
    else:
        grade = "unmatched"
    return dict(record_pointer=f"/{index}", bacdive_id=bacdive, outside_originals=count, grade=grade,
                identity_status=state, name_owner_pointers=[n["owner_pointer"] for n in names],
                collection_field_pointers=[f["pointer"] for f in source["raw_collection_fields"]],
                same_taxon_data_rows=same_taxon, identity_candidate_data_rows=[c["data_row"] for c in candidates],
                supported_data_row=number, supported_record_including_header=number + 1 if number else None)


def measure(root, raw, phase, folder):
    previous = None
    if phase == "full":
        previous = private_bytes(folder / "pilot.json")
        require(hashlib.sha256(previous).hexdigest() == PILOT_SHA, "Genuine saved manuscript pilot required")
    stock(root)
    enrolled = {int(n): (occ, sha, role) for n, occ, sha, role in
                csv.reader(io.StringIO(pinned(root, CENSUS).decode()), delimiter="\t")}
    case = json.loads(pinned(root, CONTROL_SOURCE))
    control_table, = csv.DictReader(io.StringIO(pinned(root, CONTROL_TABLE).decode()), delimiter="\t")
    require(len(enrolled) == 775 and enrolled[case["ordinal"]] ==
            (case["occurrence_id"], case["row_sha256"], "authored"), "Manuscript case identity differs")
    table = CompactCompilation.read(io.BytesIO(pinned(root, DATASET)), fields=FIELDS)
    taxon_index = defaultdict(list)
    for row, fields in table.rows.items():
        taxon_index[table.species(fields)].append(row)
    counts, membership_hash = membership(root, enrolled) if phase == "full" else (Counter(), None)
    needed = set(counts) | {CONTROL_INDEX}
    with closing(db_image(root, CAT)) as native:
        catalogue = {i: bid for i, bid in native.execute("SELECT record_index,bacdive_id FROM records") if i in needed}
    require(catalogue.keys() == needed and catalogue[CONTROL_INDEX] == case["bacdive_id"], "Missing native record")
    # Request identity fields only from the maintained reader. Ownership indexes use every raw record.
    selected = {i: {"bacdive_id": bid, "observations": {}} for i, bid in catalogue.items()}
    sources, owners, aliases = raw_identities(raw, selected)
    rows = {i: record_result(table, taxon_index, i, catalogue[i], counts[i], sources[i], owners, aliases)
            for i in sorted(needed)}
    canary = dict(rows[CONTROL_INDEX], outside_originals=0)
    number = canary["supported_data_row"]
    require(number is not None and number + 1 == int(control_table["record"])
            and all(table.rows[number][k] == control_table[k] for k in FIELDS)
            and {v[2] for v in case["field_to_reference_item_and_doi"]} ==
            {COMPILATION, control_table["article doi"]}, "Manuscript control is different")
    control_inputs = {k: v for k, v in PINS.items() if k not in {INDEX, GROUPS}}
    control = dict(inputs=control_inputs, raw_sha256=RAW_SHA, source_case=case["ordinal"], record=canary)
    if previous is None:
        return control
    require(previous == encoded(control), "Manuscript control differs in full replay")
    cohort = [rows[i] for i in sorted(counts)]
    grades = Counter(r["grade"] for r in cohort)
    weighted = Counter()
    for r in cohort:
        weighted[r["grade"]] += r["outside_originals"]
    row_uses = Counter(r["supported_data_row"] for r in cohort if r["grade"] == "strain_supported")
    taxon_only = [r for r in cohort if r["same_taxon_data_rows"] and not r["identity_candidate_data_rows"]]
    return dict(inputs=PINS, raw_sha256=RAW_SHA, pilot_sha256=PILOT_SHA, membership_sha256=membership_hash,
                figshare_data_rows=len(table.rows), raw_records=len(cohort), outside_originals=counts.total(),
                supported_distinct_dataset_rows=len(row_uses),
                supported_rows_used_by_multiple_records=sum(n > 1 for n in row_uses.values()),
                taxon_only_without_strain_candidate=len(taxon_only),
                record_grades=grades, original_grades=weighted, records=cohort)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["pilot", "full"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    content = encoded(measure(args.root, args.raw, args.phase, args.out))
    target = args.out / (args.phase + ".json")
    save_once(target, content, allow_existing_identical=True)
    require(private_bytes(target) == content, "Persisted receipt differs")
    print(hashlib.sha256(content).hexdigest())
