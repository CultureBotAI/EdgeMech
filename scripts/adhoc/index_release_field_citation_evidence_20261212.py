"""Index same-occurrence field/reference evidence for the September released DOI roster.

EdgeMech #321, 2026-12-12. Read the frozen roster, predicate maps and subsequent
raw-owner evidence. Write private pilot.sqlite or full.sqlite. Look up a reviewer
row with SELECT * FROM originals WHERE ordinal = ? using a read-only connection.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from catalog_bacdive_dois_20261209 import doi_literals
from compare_release_doi_field_candidates_20261211 import (
    CONTROL,
    PILOT,
    classify,
    lines,
    physical_roster,
    sources,
)
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE
from verify_bacdive_med_completeness_20261210 import checked_file, require

COMPARISON = "released-doi-field-candidate-join-20261211"
BASELINES = {
    "pilot": ("verified-pilot.json", "bd1a1c2eeb8e69cb3e5d25442594da126f3da8b1116cd4969ce8e566dcdb27fe"),
    "full": ("verified-full.json", "1a1d03b9be08db1ff6ffeee73798de977a12baa708fad88a74aba79e0f12238f"),
}
FULL_ROSTER = "f1fa32fdb1ad6c177956ecf6111eab89c03ed9b7d8e5b9ff2afad35b1374c7b3"
PARTIAL = ("partial-field-citation-positions-4308-20261211/partial-positions.jsonl",
           "276460337a5ddd1275cd21f4a4a6e36881b556bcd601c863295faf3b1d2966da")
DIAGNOSTICS = ("released-doi-retained-diagnostic-361-20261211/full.json",
               "d1dcfe879663074afe975a49bdf0f297e4db4ce10d51e7b35a720d69c950eed0")
RAW_OWNERS = ("residual-raw-citation-owners-20261211/full.json",
              "b1883ed8cf31b74b209a598da40454c2b382d5fc5a9c5d4df884f2981a3bef97")
OUTSIDE = "outside_physically_mapped_population"
SOME = "matched_some_alternative_positions"


def json_text(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def identity(ordinal, physical):
    return occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                         row_number=ordinal, row_sha256=physical["row_sha256"])


def numbered_binding(binding, index, items, doi):
    paths = binding["candidate_items"]
    require(isinstance(paths, list) and len(set(paths)) == len(paths) and all(
        re.fullmatch(rf"/{index}/Reference(?:/(?:0|[1-9][0-9]*))?", path) for path in paths),
        "Numbered item outside its record or repeated")
    matches = []
    if len(paths) == 1:
        owner = paths[0]
        item = items.get(owner, {})
        for field, raw, key in item.get("dois", []):
            require(item.get("role") == "reference_doi" and field == owner + "/doi~1url"
                    and list(doi_literals(raw)) == [(raw, 0, len(raw), key)],
                    "DOI does not belong to the typed field of the numbered item")
            if key == doi and field not in matches:
                matches.append(field)
    return dict(reference_id=binding["reference_id"], candidate_items=paths, matching_doi_fields=matches)


def map_evidence(record, row, doi):
    status = classify(record, row, doi)
    index = record["record_index"]
    require(type(index) is int and index >= 0, "Expected a physical raw record index")
    result = []
    for candidate in row["candidates"]:
        position = candidate["position"]
        require(isinstance(position, list) and position
                and all(v is None or (type(v) is int and v >= 0) for v in position),
                "Expected numeric source coordinates or a null component")
        bindings = [numbered_binding(b, index, record["citation_items"], doi)
                    for b in candidate["reference_bindings"]]
        require(any(b["matching_doi_fields"] for b in bindings) == (doi in candidate["doi"]),
                "Resolved numbered fields disagree with the candidate DOI set")
        result.append(dict(position=position, bindings=bindings))
    require(len({tuple(c["position"]) for c in result}) == len(result), "Repeated source position")
    return status, result


def later_rows(root):
    original = json.loads(checked_file(root / DIAGNOSTICS[0], DIAGNOSTICS[1]))["rows"]
    later = json.loads(checked_file(root / RAW_OWNERS[0], RAW_OWNERS[1]))
    state = "exact_raw_item_and_immediate_numbered_doi"
    require(later["authenticated_inputs"]["published_locators"] == DIAGNOSTICS[1]
            and len(original) == later["selected"] == later["newly_accounted"] == 361
            and later["status"] == {state: 361}, "Later raw-owner source or extent differs")
    membership = hashlib.sha256()
    result = {}
    for r in sorted(original, key=lambda r: r["ordinal"]):
        n, field = r["ordinal"], r["numbered_doi_pointer"]
        require(type(n) is int and n not in result and r["status"] == "matched_item_reference_doi"
                and re.fullmatch(r"/[0-9]+/Reference(?:/[0-9]+)?/doi~1url", field),
                "Repeated or invalid retained reference")
        membership.update(encode([n, r["row_sha256"], r["retained_diagnostic_row_sha256"],
                                  r["owner_pointer_sha256"], field, r["doi"]]))
        evidence = {k: r[k] for k in ("numbered_reference_id", "numbered_doi_pointer", "owner_pointer_sha256",
                                      "producer_row_sha256", "retained_diagnostic_row_sha256")}
        evidence.update(status=state, numbered_item_pointer=field.rsplit("/", 1)[0])
        result[n] = (r["row_sha256"], r["doi"], evidence)
    require(membership.hexdigest() == later["confirmed_membership_sha256"], "Raw-owner membership differs")
    return result


def verify_partial(db, root):
    fingerprint = hashlib.sha256()
    for n, pin, doi, text in db.execute(
        "SELECT ordinal,row_sha256,doi,candidates FROM originals WHERE map_status=? ORDER BY ordinal", (SOME,)
    ):
        rows = json.loads(text)
        matched = [r["position"] for r in rows if any(b["matching_doi_fields"] for b in r["bindings"])]
        fingerprint.update(encode(dict(ordinal=n, row_sha256=pin, doi=doi, candidate_positions=[
            r["position"] for r in rows], doi_matched_positions=matched)))
    checked_file(root / PARTIAL[0], PARTIAL[1])
    require(fingerprint.hexdigest() == PARTIAL[1], "Mismatch with the saved partial-position supplement")


def build(root, pilot):
    phase = "pilot" if pilot else "full"
    name, pin = BASELINES[phase]
    baseline = json.loads(checked_file(root / COMPARISON / name, pin))
    rows, counts, _ = physical_roster(root, PILOT if pilot else FULL_ROSTER, pilot)
    maps = {p: source for p, source in sources(root).items() if counts[p]}
    require(dict(maps.values()) == baseline["compared_map_pins"], "Different source maps")
    with sqlite3.connect(":memory:") as db:
        db.execute("""CREATE TABLE originals (
            ordinal INTEGER PRIMARY KEY, occurrence_id TEXT NOT NULL, row_sha256 TEXT NOT NULL,
            predicate TEXT NOT NULL, doi TEXT NOT NULL, map_status TEXT NOT NULL,
            map_source_class TEXT, map_sha256 TEXT, record_pointer TEXT,
            candidates TEXT NOT NULL, later_raw_owner TEXT)""")
        insert = "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?,?,?)"
        for pred, source in maps.items():
            for record in lines(root, source):
                for row in record["originals"]:
                    n = row["ordinal"]
                    if n not in rows:
                        continue
                    physical = rows[n]
                    require(type(n) is int and pred == physical["predicate"]
                            and row["row_sha256"] == physical["row_sha256"]
                            and row["occurrence_id"] == identity(n, physical), "Different physical identity")
                    status, positions = map_evidence(record, row, physical["doi"])
                    db.execute(insert, (n, row["occurrence_id"], row["row_sha256"], pred, physical["doi"], status,
                                        row["source_class"], source[1], f"/{record['record_index']}",
                                        json_text(positions), None))
        if not pilot:
            for n, (row_sha, doi, latest) in later_rows(root).items():
                physical = rows[n]
                require((row_sha, doi) == (physical["row_sha256"], physical["doi"]), "Different raw-owner original")
                db.execute(insert, (n, identity(n, physical), row_sha, physical["predicate"], doi, OUTSIDE,
                                    None, None, latest["numbered_item_pointer"].rsplit("/Reference", 1)[0],
                                    "[]", json_text(latest)))
            verify_partial(db, root)
        fingerprint, statuses = hashlib.sha256(), Counter()
        for n, row_sha, doi, status in db.execute("SELECT ordinal,row_sha256,doi,map_status FROM originals ORDER BY ordinal"):
            fingerprint.update(encode([n, row_sha, doi, status]))
            statuses[status] += 1
        require(fingerprint.hexdigest() == baseline["row_disposition_sha256"]
                and statuses == baseline["dispositions"] and statuses.total() == len(rows),
                "Different population or per-original status")
        row = db.execute("SELECT * FROM originals WHERE ordinal=?", (CONTROL,)).fetchone()
        expected = [{"position": [4, 0, 3], "bindings": [{"reference_id": "32480",
                     "candidate_items": ["/10001/Reference/3"],
                     "matching_doi_fields": ["/10001/Reference/3/doi~1url"]}]}]
        require(row[1] == baseline["control"]["occurrence_id"] and row[5] == "matched_unique_position"
                and json.loads(row[9]) == expected, "Different physical control or numbered citation")
        db.commit()
        return db.serialize(), row


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=["pilot", "full"])
    cli.add_argument("--root", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True, help="Private output directory")
    args = cli.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    data, control = build(args.root, True)
    if args.phase == "full":
        require(protected(args.out / "pilot.sqlite") == data, "Saved one-original database differs")
        data, actual = build(args.root, False)
        require(actual == control, "Full database did not reproduce the control")
    path = args.out / (args.phase + ".sqlite")
    publish(path, data, allow_identical=True)
    require(protected(path) == data, "Persisted SQLite database differs")


if __name__ == "__main__":
    main()
