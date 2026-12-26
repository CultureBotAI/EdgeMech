"""Read back the EdgeMech BacDive DOI catalogue against the pinned raw JSON, 2026-12-09.

Inputs are a private SQLite catalogue and the original BacDive download. Print
a bibliographic accounting receipt. Open the database read-only and reconstruct
the expected DOI spans and record-local reference links independently.
"""

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import stat
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

START = re.compile(r"(?<![0-9])10\.[0-9]{4,9}/")
CANARY = 9045
# Public bibliographic identity lookups on 2026-12-09. Each match requires the
# PMID and exact malformed field in the frozen download. Report these outside
# the table of literal DOI occurrences so their different provenance survives.
ATTRIBUTIONS = {
    ("12630905", "10.1042/"): (
        "10.1042/ba20020077", "https://openalex.org/W2006917758",
    ),
    ("16529380", "10.1094/ MPMI -19-0181"): (
        "10.1094/MPMI-19-0181", "https://apsjournals.apsnet.org/doi/10.1094/MPMI-19-0181",
    ),
}
COUNT_KEYS = {
    "records": "record_count",
    "doi_occurrences": "doi_occurrence_count",
    "reference_entries": "reference_entry_count",
    "field_reference_links": "field_reference_link_count",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reference_id(raw):
    if type(raw) not in (str, int):
        return None
    digits = str(raw).strip()
    return (digits.lstrip("0") or "0") if re.fullmatch(r"[0-9]+", digits) else None


def spans(value):
    for start in START.finditer(value):
        end = start.end()
        while end < len(value):
            char = value[end]
            if char.isspace() or ord(char) < 32 or char in '\x7f"|':
                break
            end += 1
        if end > start.end():
            original = value[start.start():end]
            lookup = "".join(char.lower() if "A" <= char <= "Z" else char for char in original)
            yield original, start.start(), end, lookup


def source_rows(index, record, malformed):
    base = f"/{index}"
    root = base + "/Reference"
    references = record.get("Reference")
    entries = {}
    if isinstance(references, list):
        entries = {f"{root}/{i}": item for i, item in enumerate(references) if isinstance(item, dict)}
    elif isinstance(references, dict):
        entries[root] = references
    doi_entries = set()
    anchors = []
    observations = []
    local_exceptions = []
    pending = [(base, "", record, None, None)]
    while pending:
        path, leaf_name, value, entry, parent = pending.pop()
        if path in entries:
            entry = path
        if isinstance(value, dict):
            if "@ref" in value:
                raw = value["@ref"]
                loc = path + "/@ref"
                if isinstance(raw, list):
                    anchors.extend((path, f"{loc}/{i}", item) for i, item in enumerate(raw))
                else:
                    anchors.append((path, loc, raw))
            for name, child in value.items():
                encoded = name.replace("~", "~0").replace("/", "~1")
                pending.append((path + "/" + encoded, name, child, entry, value))
        elif isinstance(value, list):
            pending.extend((f"{path}/{i}", "", item, entry, None) for i, item in enumerate(value))
        elif isinstance(value, str) and "10." in value:
            role = "text_candidate"
            if path == base + "/General/doi":
                role = "record_doi"
            elif entry and path == entry + "/doi~1url":
                role = "reference_doi"
            elif leaf_name in {"DOI", "doi"}:
                role = "bibliography_doi"
            complete_starts = set()
            for token, start, end, key in spans(value):
                complete_starts.add(start)
                identifier = None
                if entry is not None:
                    doi_entries.add(entry)
                    identifier = reference_id(entries[entry].get("@id"))
                observations.append((path, role, token, start, end, key, entry, identifier))
            for prefix in START.finditer(value):
                if prefix.start() in complete_starts:
                    continue
                citation = entries[entry] if entry else (parent or {})
                pmid = reference_id(citation.get("pubmed", citation.get("Pubmed-ID")))
                ref_id = reference_id(citation.get("@id")) if entry else None
                typed = leaf_name in {"DOI", "doi", "doi/url"}
                raw = value if typed else prefix.group()
                resolution = ATTRIBUTIONS.get((pmid, raw))
                local_exceptions.append({
                    "record_index": index, "bacdive_id": record["General"]["BacDive-ID"],
                    "pointer": path, "role": role, "raw_value": raw, "start_char": prefix.start(),
                    "disposition": "empty_suffix" if prefix.end() == len(value) else "suffix_starts_with_delimiter",
                    "source_pmid": pmid, "source_reference_id": ref_id, "source_reference_pointer": entry,
                    "attributed_doi": resolution[0] if resolution else None,
                    "attribution_url": resolution[1] if resolution else None,
                    "attribution_status": "external_bibliographic_lead" if resolution else "unresolved",
                })

    cited = {reference_id(entries[entry].get("@id")) for entry in doi_entries} - {None}
    entry_rows = []
    for path, item in entries.items():
        raw = item.get("@id")
        identifier = reference_id(raw)
        if path in doi_entries or identifier in cited:
            entry_rows.append((path, identifier, json.dumps(raw), int(path in doi_entries)))
    link_rows = []
    for owner, path, item in anchors:
        identifier = reference_id(item)
        if identifier in cited:
            link_rows.append((owner, path, identifier, json.dumps(item)))
    for row in local_exceptions:
        key = row["source_reference_id"]
        row["same_id_reference_pointers"] = sorted(path for path, item in entries.items()
                                                   if key and reference_id(item.get("@id")) == key)
        row["field_reference_links"] = sorted(
            ({"owner_pointer": owner, "ref_pointer": path, "raw_reference_id": item}
             for owner, path, item in anchors if key and reference_id(item) == key),
            key=lambda link: link["ref_pointer"],
        )
        malformed.append(row)
    return {
        "records": [(record["General"]["BacDive-ID"],)],
        "doi_occurrences": observations,
        "reference_entries": entry_rows,
        "field_reference_links": link_rows,
    }


def audit(db, raw, phase):
    require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite integrity check failed")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "SQLite foreign-key check failed")
    meta = dict(db.execute("SELECT key,value FROM metadata"))
    for key, expected in {"schema_version": "1", "raw_sha256": RAW_SHA, "phase": phase,
                          "scientific_review_credit": "0"}.items():
        require(meta.get(key) == expected, f"Catalogue metadata mismatch for {key}")
    totals = Counter()
    roles = Counter()
    malformed = []
    input_count = 0
    for index, record in iter_records(raw):
        input_count += 1
        if phase == "canary" and record["General"]["BacDive-ID"] != CANARY:
            continue
        expected_rows = source_rows(index, record, malformed)
        for table, expected in expected_rows.items():
            stored = db.execute(f"SELECT * FROM {table} WHERE record_index=?", (index,))
            require(Counter(tuple(row[1:]) for row in stored) == Counter(expected),
                    f"Persisted rows differ from raw source at /{index} for {table}")
            totals[table] += len(expected)
        roles.update(row[1] for row in expected_rows["doi_occurrences"])
    require(totals["records"] > 0 and (phase == "full" or totals["records"] == 1), "Unexpected record selection")
    require(meta.get("input_record_count") == str(input_count), "Input record count mismatch")
    for table, key in COUNT_KEYS.items():
        count = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        require(count == totals[table] and meta.get(key) == str(count), f"Catalogue total mismatch for {table}")
    distinct = db.execute("SELECT count(DISTINCT normalized_doi) FROM doi_occurrences").fetchone()[0]
    return {"verification": "passed", "phase": phase, "raw_sha256": RAW_SHA, "input_record_count": input_count,
            "counts": dict(totals), "roles": dict(roles), "distinct_candidate_keys": distinct,
            "lexical_doi_start_count": totals["doi_occurrences"] + len(malformed),
            "malformed_doi_fields": sorted(malformed, key=lambda item: (item["record_index"], item["pointer"],
                                                                        item["start_char"])),
            "scientific_review_credit": 0}


def catalog_identity(catalog):
    info = catalog.lstat()
    require(stat.S_ISREG(info.st_mode) and not (info.st_mode & 0o077),
            "Expected a private regular catalogue")
    for suffix in ("-wal", "-journal", "-shm"):
        require(not catalog.with_name(catalog.name + suffix).exists(),
                "Expected a standalone catalogue without SQLite sidecars")
    return info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns


def verify(raw, catalog, phase):
    identity = catalog_identity(catalog)
    # Hash and query the same standalone image, including when the source path changes.
    with TemporaryDirectory(prefix="bacdive-readback-") as stage:
        snapshot = Path(stage) / "catalog.sqlite"
        shutil.copyfile(catalog, snapshot)
        snapshot.chmod(0o400)
        uri = snapshot.resolve().as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            result = audit(db, raw, phase)
        with snapshot.open("rb") as stream:
            result["catalog_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    require(catalog_identity(catalog) == identity, "Catalogue changed during readback")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--phase", choices=("canary", "full"), required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.raw, args.catalog, args.phase), sort_keys=True))


if __name__ == "__main__":
    main()
