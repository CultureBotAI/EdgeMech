"""Replay complete citation cells and numbered-item ownership for September release DOI rows.

EdgeMech #321, 2026-12-12. Read the frozen release, producer, raw BacDive source and
field index. Write private release-ordered JSONL and per-work counts for the 198,132
originals with enumerable field positions. The 362 diagnostic cases have separate receipts.
"""

import argparse
import gzip
import io
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_private_report_20261210 import publish
from replay_partial_bacdive_publication_cells_20261212 import (
    INDEX,
    MEMBER,
    MODULES,
    PINS,
    RELATION,
    RELEASE,
    candidate_cells,
    checked_file,
    committed,
    digest,
    entry_selectors,
    iter_records,
    occurrence_id,
    require,
    scan,
)

PILOT = 3140954
PILOT_ROWS = "2a50aecf476a9f78cd2f5cb1b81c2e1716abf41f041444d052edc669040eb308"
PILOT_REPORT = "0a4dc8128074f4f70de6a79ed328fc6579677cf923e216b0a9194d97d6f589a7"
STATES = {
    "matched_unique_position": 193772,
    "matched_all_alternative_positions": 52,
    "matched_some_alternative_positions": 4308,
}


def load_cohort(db, root, pilot):
    db.deserialize(checked_file(root / "release-field-citation-evidence-20261212/full.sqlite", INDEX))
    db.executescript("""
        CREATE TEMP TABLE physical(n INTEGER PRIMARY KEY, rec INTEGER, sig TEXT, subject TEXT, target TEXT, cell TEXT);
        CREATE INDEX physical_rec ON physical(rec);
        CREATE TEMP TABLE producer(sig TEXT, file_line INTEGER PRIMARY KEY, pin TEXT);
        CREATE INDEX producer_sig ON producer(sig);
        CREATE TEMP TABLE results(n INTEGER PRIMARY KEY, payload BLOB NOT NULL);
    """)
    where = "map_status IN (?, ?, ?)"
    params = list(STATES)
    if pilot:
        where += " AND ordinal=?"
        params.append(PILOT)
    db.execute("INSERT INTO physical(n,rec) SELECT ordinal, CAST(substr(record_pointer,2) AS INTEGER) "
               "FROM originals WHERE " + where, params)
    counts = dict(db.execute("SELECT map_status, COUNT(*) FROM physical JOIN originals ON ordinal=n GROUP BY 1"))
    require(counts == ({"matched_all_alternative_positions": 1} if pilot else STATES), "Cohort differs")
    return {r[0] for r in db.execute("SELECT n FROM physical")}


def bind_physical(db, kg, enrolled):
    wanted = set()

    def capture_original(n, line, row):
        saved = db.execute("SELECT row_sha256, occurrence_id, predicate, doi FROM originals WHERE ordinal=?", (n,)).fetchone()
        pin = digest(line)
        oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                            row_number=n, row_sha256=pin)
        cell = row["publications"]
        dois = [t for t in cell.split("|") if t.startswith("doi:")]
        require((pin, oid, row["predicate"], dois) == (saved[0], saved[1], saved[2], ["doi:" + saved[3]]),
                f"Release row or physical DOI differs on {n}")
        require(row["primary_knowledge_source"] == "infores:bacdive" and row["relation"] == RELATION,
                f"Unexpected physical source at {n}")
        sig = digest(encode(row))
        wanted.add(sig)
        db.execute("UPDATE physical SET sig=?,subject=?,target=?,cell=? WHERE n=?",
                   (sig, row["subject"], row["object"], cell, n))

    def capture_producer(n, line, row):
        sig = digest(encode(row))
        if sig in wanted:
            db.execute("INSERT INTO producer VALUES(?,?,?)", (sig, n + 1, digest(line)))

    scan(kg / "data/merged/20260929/merged-kg_edges.tsv", MEMBER, lambda n, _: n in enrolled, capture_original)
    scan(kg / "data/transformed/bacdive/edges.tsv", PINS["producer"],
         lambda _, line: b"doi:" in line, capture_producer)
    missing = db.execute("SELECT n FROM physical WHERE NOT EXISTS "
                         "(SELECT 1 FROM producer WHERE producer.sig=physical.sig) LIMIT 1").fetchone()
    require(missing is None, f"Missing exact finalized producer correspondence: {missing}")


def check_source(db, row, record, idx, selectors):
    edge = dict(subject=row["subject"], object=row["target"])
    candidates = candidate_cells(record, idx, row, edge, selectors)
    matching = [r for r in candidates if r["cell"] == row["cell"]]
    recorded = [c["position"] for c in json.loads(row["candidates"]) if c["bindings"][0]["matching_doi_fields"]]
    require(matching and [r["position"] for r in matching] == recorded, f"Cell/position disagreement at {row['n']}")
    if len(candidates) == 1:
        status = "matched_unique_position"
    elif len(matching) == len(candidates):
        status = "matched_all_alternative_positions"
    else:
        status = "matched_some_alternative_positions"
    require(status == row["map_status"], "Raw position class differs from frozen index")
    produced = [list(p) for p in db.execute("SELECT file_line,pin FROM producer WHERE sig=? ORDER BY file_line",
                                            (row["sig"],))]
    return dict(ordinal=row["n"], occurrence_id=row["occurrence_id"], row_sha256=row["row_sha256"],
                doi=row["doi"], map_status=status, complete_cell_sha256=digest(row["cell"].encode()),
                candidates=len(candidates), matched=[dict(position=c["position"], item=c["item"], ref=c["reference"])
                                                     for c in matching], producer_lines=produced)


def reconcile(db, kg):
    records = {r[0] for r in db.execute("SELECT DISTINCT rec FROM physical")}
    predicates = [r[0] for r in db.execute("SELECT DISTINCT predicate FROM physical JOIN originals ON n=ordinal")]
    selectors = {p: entry_selectors(kg / "data/raw", p) for p in predicates}
    query = """SELECT p.*,o.occurrence_id,o.row_sha256,o.doi,o.map_status,o.candidates,o.predicate
               FROM physical p JOIN originals o ON p.n=o.ordinal WHERE p.rec=? ORDER BY p.n"""
    for idx, record in iter_records(kg / "data/raw/bacdive_strains.json"):
        if idx in records:
            records.remove(idx)
            for row in db.execute(query, (idx,)):
                checked = check_source(db, row, record, idx, selectors[row["predicate"]])
                db.execute("INSERT INTO results VALUES(?,?)", (row["n"], encode(checked)))
    require(not records, "Frozen raw record missing")


def evidence(db, verified_pilot):
    output = io.BytesIO()
    works = defaultdict(Counter)
    totals = Counter()
    control = None
    with gzip.GzipFile(filename="", mode="wb", fileobj=output, mtime=0, compresslevel=6) as stream:
        for (data,) in db.execute("SELECT payload FROM results ORDER BY n"):
            row = json.loads(data)
            stream.write(data)
            if row["ordinal"] == PILOT:
                control = data
            count = Counter(originals=1, candidates=row["candidates"], matched_positions=len(row["matched"]),
                            exact_producer_rows=len(row["producer_lines"]))
            owner_count = len({r["item"] for r in row["matched"]})
            count["one_numbered_item" if owner_count == 1 else "multiple_numbered_items"] = 1
            count["one_position" if len(row["matched"]) == 1 else "multiple_positions"] = 1
            count[row["map_status"]] = 1
            totals.update(count)
            works[row["doi"]].update(count)
    require(control is not None and (verified_pilot is None or verified_pilot == control), "Pilot differs at full scope")
    return output.getvalue(), dict(totals=totals, distinct_dois=len(works), works=works)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    is_pilot = args.phase == "pilot"
    prior = None
    if not is_pilot:
        require(digest(protected(args.out / "pilot.json")) == PILOT_REPORT, "Saved pilot summary differs")
        raw = protected(args.out / "pilot.jsonl.gz")
        require(digest(raw) == PILOT_ROWS, "Saved pilot rows differ")
        prior = gzip.decompress(raw)
        require(json.loads(prior)["ordinal"] == PILOT, "Wrong saved pilot original")
    checked_file(args.root / "historical-bacdive-build-input/whole-file.json", PINS["historical_source"])
    for path, pin in MODULES.items():
        committed(args.kg, path, pin)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        selected = load_cohort(db, args.root, is_pilot)
        bind_physical(db, args.kg, selected)
        reconcile(db, args.kg)
        data, report = evidence(db, prior)
        require(report["totals"]["originals"] == len(selected), "Incomplete replay")
    report.update(phase=args.phase, rows_sha256=digest(data), index_sha256=INDEX, historical_modules=MODULES,
                  source_pins={k: PINS[k] for k in ("historical_source", "release_member", "producer", "raw", "property_source")})
    publish(args.out / (args.phase + ".jsonl.gz"), data, allow_identical=True)
    publish(args.out / (args.phase + ".json"), encode(report), allow_identical=True)
    print(args.phase, report["totals"], report["distinct_dois"], report["rows_sha256"])


if __name__ == "__main__":
    main()
