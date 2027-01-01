"""Index native citation positions and documented September originals at 1,115, 2026-12-14.

Inputs are the two portable work rosters, typed positions, inclusive PMID assignments,
case database, and standard DOI download. Output is a local SQLite database. An exact
literal DOI selects the same build path for a one-work pilot. Field evidence is a
separate case decision, never inferred from a bibliography position.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROSTERS = "tokyo-bulletin-after85183-20261213"
INPUTS = {
    "aliases": (
        "public-m5-witness-held-body-1109-20261213/four-verified-aliases.tsv",
        "962d0db456a8d6f6113c83a582d597f60c3e4a3381cb398e7074b1164b4933da",
    ),
    "registered": (
        f"{ROSTERS}/registered/full/work-keys.tsv.gz",
        "48c12c30f3d58030fafad2fe1cbb0e08474ade380bb9316a0fd09793da19ff5b",
    ),
    "inclusive": (
        f"{ROSTERS}/publisher-inclusive/full/work-keys.tsv.gz",
        "58a3b019ad874e7cc8e06ec13d6d42671fdde1b0aafe80ff7ffc4265357c5625",
    ),
    "positions": (
        f"{ROSTERS}/registered/full/typed-positions.tsv.gz",
        "b19d899a52ec2e9529e12720e6af3260136b1458a52b564ed4459325f31bfc85",
    ),
    "items": (
        f"{ROSTERS}/publisher-inclusive/full/item-attributions.tsv.gz",
        "4d35e06fb91491ac8dfbe5a94a0521d7ed4abe8531bd352207eb914159c605b1",
    ),
    "record_keys": (
        f"{ROSTERS}/publisher-inclusive/all-record-keys.tsv.gz",
        "ce597849025c3aa44d47a46180f9638b810718f6c2417deb17780e0524a82e77",
    ),
    "census": (
        "non-subclass-predicate-coverage-1115-20261214/cohort.sqlite",
        "6e158357c70c1f217b631c3153ca58c25164cc860d033bae9adf89fef6efc8fc",
    ),
    "standard": (
        "gold-vinegar-non-subclass-doi-1115-20261214/publisher-inclusive/by-doi.tsv.gz",
        "5f66b8b8d8605f432d20d13cc779c0718bf7178c66993041019294144432f2d6",
    ),
}
CONTEXT = (
    "context_mixed_documented",
    "context_public_m5_documented",
    "context_registered_m5_documented",
)
STRICT = (
    "strict_reviewed_pair",
    "strict_reviewed_pair_public_m5",
    "strict_reviewed_pair_registered_m5",
)
SQL = Path(__file__).with_suffix(".sql")


def verified(root, name):
    relative, expected = INPUTS[name]
    data = (root / relative).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected input digest for {name}")
    return data


def records(root, name):
    with gzip.open(io.BytesIO(verified(root, name)), "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def index_records(rows, key, columns=None):
    indexed = {}
    for row in rows:
        identity = row[key]
        if not identity or identity in indexed:
            raise ValueError(f"Missing or duplicate {key}: {identity}")
        indexed[identity] = row if columns is None else tuple(row[k] for k in columns)
    return indexed


def native_positions(root, roster, registered, selected):
    items = index_records(records(root, "items"), "item_pointer")
    for data_line, r in enumerate(records(root, "positions"), 1):
        series = r["series"]
        pointer = r["pointer"]
        role = r["source_role"]
        record = int(r["bacdive_id"])
        doi = registered_doi = r["doi"]
        if role not in {"reference", "bibliography", "reference_doi", "bibliography_doi"}:
            raise ValueError(f"Unknown native citation role at {pointer}")
        source = None
        if series == "pmid_item":
            source = items.pop(pointer)
            if (str(record), r["pmid"], role, f"/{r['raw_index']}") != (
                source["v11_bacdive_id"],
                source["pmid"],
                source["native_role"],
                source["record_pointer"],
            ):
                raise ValueError(f"Native identity mismatch at {pointer}")
            doi = source["publisher_inclusive_effective_doi"]
            if registered_doi and registered_doi != doi:
                raise ValueError(f"Conflicting registered and inclusive item DOI at {pointer}")
        elif series not in {"literal", "title_item"}:
            raise ValueError(f"Unknown series {series}")
        if (doi and doi not in roster) or (registered_doi and registered_doi not in registered):
            raise ValueError(f"Position outside its work roster at {pointer}")
        if selected is None or doi in selected:
            details = {k: v for k, v in source.items() if v} if source else None
            yield (
                data_line,
                int(r["raw_index"]),
                record,
                series,
                pointer,
                int(r["start_char"]) if r["start_char"] else None,
                int(r["end_char"]) if r["end_char"] else None,
                role,
                r["raw_doi_spelling"] or None,
                r["pmid"] or None,
                registered_doi or None,
                doi or None,
                json.dumps(details, ensure_ascii=False) if details else None,
            )
    if items:
        raise ValueError("Inclusive item pointers absent from the native position stream")


def build(root, out, wanted=None, indexed_work=None):
    if wanted is not None and indexed_work is not None:
        raise ValueError("Choose one selection mode")
    if any(key is not None and not key.strip() for key in (wanted, indexed_work)):
        raise ValueError("An explicit work selector must contain a DOI")
    if os.path.lexists(out):
        raise FileExistsError(out)
    registered = index_records(records(root, "registered"), "doi", ()).keys()
    roster = index_records(records(root, "inclusive"), "doi", ()).keys()
    standard = index_records(records(root, "standard"), "doi", (*CONTEXT, *STRICT))
    if set(standard) != roster or not registered <= roster:
        raise ValueError("Work populations disagree")
    if wanted is not None and wanted not in roster:
        raise ValueError("Selected DOI absent from the publisher-inclusive roster")
    alias_rows = csv.DictReader(io.StringIO(verified(root, "aliases").decode()), delimiter="\t")
    aliases = index_records(alias_rows, "literal_key", ("acquisition_work",))
    if not aliases.keys() <= roster or any(not v[0] or v[0] in aliases for v in aliases.values()):
        raise ValueError("Article aliases must map roster keys to terminal indexed works")
    article_keys = {k: aliases[k][0] if k in aliases else k for k in roster}
    selected = None
    if wanted is not None:
        selected = {wanted}
    if indexed_work is not None:
        selected = {k for k, article in article_keys.items() if article == indexed_work}
        if not selected:
            raise ValueError("Selected indexed work absent from the article roster")
    with TemporaryDirectory(dir=out.parent) as tmp:
        scratch = Path(tmp)
        census = scratch / "census.sqlite"
        census.write_bytes(verified(root, "census"))
        staged = scratch / "positions.sqlite"
        # ATTACH inherits URI handling from the primary connection on Linux.
        with closing(sqlite3.connect(staged, uri=True)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute(
                "ATTACH DATABASE ? AS c", (census.resolve().as_uri() + "?mode=ro&immutable=1",)
            )
            db.executescript(SQL.read_text(encoding="utf-8"))
            db.executemany(
                "INSERT INTO works VALUES (?,?)",
                ((k, int(k in registered)) for k in (selected or roster)),
            )
            db.executemany(
                "INSERT INTO article_keys VALUES (?,?)",
                ((k, article_keys[k]) for k in (selected or roster)),
            )
            db.executemany(
                "INSERT INTO positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                native_positions(root, roster, registered, selected),
            )
            expected_links = {
                (int(r["bacdive_id"]), r["doi"])
                for r in records(root, "record_keys")
                if selected is None or r["doi"] in selected
            }
            actual_links = db.execute(
                "SELECT DISTINCT bacdive_id,doi FROM positions WHERE doi IS NOT NULL"
            )
            if set(actual_links) != expected_links:
                raise ValueError("Native positions do not recover the signed record/work links")
            db.execute("""INSERT INTO direct_decisions
                SELECT d.o,d.occ,d.h,d.doi,d.work,d.fam,d.cl,d.flag
                FROM c.dc d JOIN originals p ON (d.o,d.occ,d.h)=(p.ordinal,p.occurrence_id,p.row_sha256)
                JOIN works w ON w.doi=d.doi""")
            for row in db.execute("SELECT * FROM work_coverage"):
                key, *actual = row
                expected = [int(value) for value in standard[key]]
                if actual != expected:
                    raise ValueError(
                        f"{key}: per-work context/strict counts {actual} differ from {expected}"
                    )
            db.executemany(
                "INSERT INTO source_inputs VALUES (?,?)", ((k, v[1]) for k, v in INPUTS.items())
            )
            db.execute("INSERT INTO snapshot VALUES (?,?,?)", (1115, wanted, indexed_work))
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check failed")
        os.link(staged, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--work", help="One exact literal roster key.")
    selection.add_argument("--indexed-work", help="All literal keys for one indexed article.")
    args = parser.parse_args()
    build(args.evidence, args.out, args.work, args.indexed_work)
