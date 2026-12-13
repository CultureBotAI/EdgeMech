"""Append one registered article DOI to its native PMID-only bibliography positions.

EdgeMech citation-coverage review, 2026-12-13. Inputs are the three frozen
portable TSV streams and an authenticated JSON projection of the article and
native pointers. Outputs are successor streams and a count/digest receipt.
The first registration appends provenance columns. Later registrations reuse
them for the new work and its previously unassigned items, after reconciling
the previous work and item registrations and checking for unassigned siblings.
"""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

WORK_COLUMNS = ["registered_article_pmid", "registered_bibliography_items",
                "registered_attribution_role", "registered_source_sha256"]
ITEM_COLUMNS = ["registered_article_doi", "registered_attribution_role",
                "registered_source_sha256", "effective_doi_after_registration"]


class RegisteredWork(NamedTuple):
    pmid: str
    count: int
    role: str
    digest: str


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_table(path, expected_sha256):
    compressed = path.read_bytes()
    require(hashlib.sha256(compressed).hexdigest() == expected_sha256,
            f"predecessor digest mismatch: {path.name}")
    data = gzip.decompress(compressed)
    require(data.endswith(b"\n") and b"\r\n" not in data, "expected LF-delimited TSV")
    header, *lines = data[:-1].decode("utf-8").split("\n")
    columns = header.split("\t")
    require(len(columns) == len(set(columns)), "duplicate column name")
    return columns, lines


def write_table(directory, name, header, rows):
    path = directory / name
    with gzip.GzipFile(filename=str(path), mode="wb", mtime=0) as out:
        out.write(("\t".join(header) + "\n").encode())
        for line in rows:
            out.write((line + "\n").encode())


def has_registration_columns(header, columns):
    if set(header).isdisjoint(columns):
        return False
    require(header[-len(columns):] == columns, "incomplete or misplaced registration columns")
    return True


def extend_works(path, expected_sha256, directory, doi, pmid, role, digest, count):
    header, rows = read_table(path, expected_sha256)
    require(header[0] == "doi", "expected DOI as the work key")
    require(all(line.count("\t") == len(header) - 1 for line in rows),
            "work row width differs from header")
    keys = [row.partition("\t")[0] for row in rows]
    require(keys == sorted(set(keys)), "work keys must be unique and sorted")
    require(doi not in keys, "registered work already occurs in predecessor")
    registered = has_registration_columns(header, WORK_COLUMNS)
    history = {}
    registered_pmids = set()
    if registered:
        for key, row in zip(keys, rows, strict=True):
            prior_pmid, prior_count, prior_role, prior_digest = row.rsplit("\t", len(WORK_COLUMNS))[1:]
            if not any((prior_pmid, prior_count, prior_role, prior_digest)):
                continue
            require(prior_pmid.isdecimal() and int(prior_pmid) > 0 and prior_count.isdecimal()
                    and int(prior_count) > 0 and prior_role and re.fullmatch(r"[0-9a-f]{64}", prior_digest),
                    f"invalid inherited registration fields for {key}")
            require(prior_pmid not in registered_pmids, f"duplicate inherited registered PMID {prior_pmid}")
            registered_pmids.add(prior_pmid)
            history[key] = RegisteredWork(prior_pmid, int(prior_count), prior_role, prior_digest)
        require(pmid not in registered_pmids, f"PMID already registered: {pmid}")
    else:
        header.extend(WORK_COLUMNS)
        rows = [row + "\t" * len(WORK_COLUMNS) for row in rows]
    new_row = [""] * len(header)
    new_row[0] = doi
    new_row[-len(WORK_COLUMNS):] = [pmid, str(count), role, digest]
    rows.append("\t".join(new_row))
    rows.sort(key=lambda line: line.partition("\t")[0])
    write_table(directory, "work-keys.tsv.gz", header, rows)
    return len(rows), registered, history


def validate_inherited_item(cells, pmid, native_role, legacy, pointer, history, registered_pmids, counts):
    prior_doi, role, digest, effective = cells[-len(ITEM_COLUMNS):]
    if any((prior_doi, role, digest)):
        work = history.get(prior_doi)
        require(work and (pmid, role, digest) == (work.pmid, work.role, work.digest)
                and native_role == "bibliography" and not legacy and effective == prior_doi,
                f"inherited item registration disagrees with its work at {pointer}")
        counts[prior_doi] += 1
    else:
        require(effective == legacy, f"inherited legacy effective DOI changed at {pointer}")
        require(effective or native_role != "bibliography" or pmid not in registered_pmids,
                f"incomplete inherited registration for PMID {pmid} at {pointer}")


def extend_positions(path, expected_sha256, directory, targets, doi, pmid, role, digest,
                     *, typed, registered, history):
    header, rows = read_table(path, expected_sha256)
    pointer_col = header.index("pointer" if typed else "item_pointer")
    record_col = header.index("bacdive_id" if typed else "v11_bacdive_id")
    role_col = header.index("source_role" if typed else "native_role")
    pmid_col = header.index("pmid")
    doi_name = "doi"
    if not typed:
        require(has_registration_columns(header, ITEM_COLUMNS) == registered,
                "work and item registration schemas disagree")
        doi_name = "effective_doi_after_registration" if registered else "effective_doi_after_three_acta"
    doi_col = header.index(doi_name)
    series_col = header.index("series") if typed else None
    spelling_col = header.index("raw_doi_spelling") if typed else None
    record_pointer_col = header.index("raw_index" if typed else "record_pointer")
    legacy_col = None if typed else header.index("effective_doi_after_three_acta")
    registered_pmids = {work.pmid for work in history.values()}
    counts = Counter()
    extra = [] if typed or registered else ITEM_COLUMNS
    seen = set()
    inherited = {}
    same_work = {}
    assigned = 0
    for i, line in enumerate(rows):
        cells = line.split("\t")
        require(len(cells) == len(header), "position row width differs from header")
        pointer = cells[pointer_col]
        effective = cells[doi_col]
        if registered and not typed:
            validate_inherited_item(cells, cells[pmid_col], cells[role_col], cells[legacy_col],
                                    pointer, history, registered_pmids, counts)
        if typed and cells[series_col] != "pmid_item":
            require(pointer not in targets, "target pointer belongs to another series")
            continue
        record_pointer = cells[record_pointer_col]
        if typed:
            record_pointer = "/" + record_pointer
            require(not cells[spelling_col], "native PMID-only position carries a literal DOI")
        require(record_pointer.startswith("/") and record_pointer[1:].isdecimal()
                and pointer.startswith(record_pointer + "/"), f"wrong native record at {pointer}")
        require(pointer not in inherited, f"duplicate native PMID position: {pointer}")
        inherited[pointer] = (record_pointer, cells[record_col], cells[pmid_col],
                              cells[role_col], effective)
        if cells[pmid_col] == pmid and cells[role_col] == "bibliography" and not effective:
            same_work[pointer] = cells[record_col]
        if pointer in targets:
            require(pointer not in seen, "duplicate target pointer")
            require(cells[pmid_col] == pmid and cells[record_col] == targets[pointer]
                    and cells[role_col] == "bibliography" and not effective,
                    f"expected unassigned bibliography position at {pointer}")
            seen.add(pointer)
            effective = doi
            if typed:
                cells[doi_col] = doi
            elif registered:
                cells[-len(ITEM_COLUMNS):] = [doi, role, digest, effective]
            else:
                cells.extend([doi, role, digest, effective])
        elif extra:
            cells.extend(["", "", "", effective])
        assigned += bool(effective)
        rows[i] = "\t".join(cells)
    require(seen == set(targets), "missing target bibliography position")
    if registered and not typed:
        require(counts == {doi: work.count for doi, work in history.items()},
                "inherited registered bibliography counts disagree with work rows")
    name = "typed-positions.tsv.gz" if typed else "item-attributions.tsv.gz"
    write_table(directory, name, header + extra, rows)
    return len(rows), assigned, inherited, same_work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("works", "items", "typed", "evidence", "output"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--predecessor-sha256s", required=True, nargs=3,
                        metavar=("WORKS_SHA256", "ITEMS_SHA256", "TYPED_SHA256"))
    parser.add_argument("--pilot-pointer")
    args = parser.parse_args()
    raw = args.evidence.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == args.evidence_sha256, "source projection digest mismatch")
    data = json.loads(raw)
    work = data["work"]
    doi, pmid, role = (work[key] for key in ("article_doi", "pmid", "attribution_role"))
    require(doi.startswith("10.") and "/" in doi and pmid.isdecimal() and int(pmid) > 0 and role,
            "incomplete registered article identity")
    require(all(c not in doi + role for c in "\t\r\n"), "invalid TSV value")
    targets = {}
    for entry in data["native_bibliography"]:
        pointer = entry["item_pointer"]
        require(pointer not in targets, "source repeats a bibliography pointer")
        targets[pointer] = str(entry["bacdive_id"])
    require(targets, "empty native bibliography source")
    selected = {args.pilot_pointer: targets[args.pilot_pointer]} if args.pilot_pointer else targets
    work_pin, item_pin, typed_pin = args.predecessor_sha256s
    require(not args.output.exists(), "output already exists")
    with TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp) / "successor"
        staging.mkdir()
        keys, registered, history = extend_works(args.works, work_pin, staging, doi, pmid, role, digest, len(selected))
        items, assigned, item_index, expected = extend_positions(
            args.items, item_pin, staging, selected, doi, pmid, role, digest,
            typed=False, registered=registered, history=history)
        typed_rows, typed_assigned, typed_index, typed_expected = extend_positions(
            args.typed, typed_pin, staging, selected, doi, pmid, role, digest,
            typed=True, registered=registered, history=history)
        require(item_index == typed_index, "inherited PMID-only positions disagree across streams")
        require(expected == targets == typed_expected, "source omits or changes native positions")
        require(assigned == typed_assigned, "effective DOI counts disagree across streams")
        receipt = {"doi": doi, "pmid": pmid, "source_sha256": digest, "targets": selected,
                   "mode": "pilot" if args.pilot_pointer else "full",
                   "predecessor_sha256": {"works": work_pin, "items": item_pin, "typed": typed_pin},
                   "work_keys": keys, "typed_positions": typed_rows, "pmid_only_items": items,
                   "assigned_pmid_only_items": assigned, "unassigned_pmid_only_items": items - assigned}
        (staging / "summary.json").write_text(json.dumps(receipt, indent=2) + "\n")
        staging.rename(args.output)


if __name__ == "__main__":
    main()
