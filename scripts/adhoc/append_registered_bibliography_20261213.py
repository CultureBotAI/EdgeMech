"""Append one registered article DOI to its native PMID-only bibliography positions.

EdgeMech citation-coverage review, 2026-12-13. Inputs are the three frozen
portable TSV streams and an authenticated JSON projection of the article and
native pointers. Outputs are successor streams and a count/digest receipt.
Historical work and item columns keep their original values.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_table(path):
    data = gzip.decompress(path.read_bytes())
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


def extend_works(path, directory, doi, pmid, role, digest, count):
    header, rows = read_table(path)
    require(header[0] == "doi", "expected DOI as the work key")
    keys = [row.partition("\t")[0] for row in rows]
    require(keys == sorted(set(keys)), "work keys must be unique and sorted")
    require(doi not in keys, "registered work already occurs in predecessor")
    extra = ["registered_article_pmid", "registered_bibliography_items",
             "registered_attribution_role", "registered_source_sha256"]
    require(set(header).isdisjoint(extra), "registered work columns already present")
    prior = [row + "\t" * len(extra) for row in rows]
    addition = "\t".join([doi] + [""] * (len(header) - 1) + [pmid, str(count), role, digest])
    prior.append(addition)
    prior.sort(key=lambda line: line.partition("\t")[0])
    write_table(directory, "work-keys.tsv.gz", header + extra, prior)
    return len(prior)


def extend_positions(path, directory, targets, doi, pmid, role, digest, *, typed):
    header, rows = read_table(path)
    pointer_col = header.index("pointer" if typed else "item_pointer")
    record_col = header.index("bacdive_id" if typed else "v11_bacdive_id")
    role_col = header.index("source_role" if typed else "native_role")
    pmid_col = header.index("pmid")
    doi_col = header.index("doi" if typed else "effective_doi_after_three_acta")
    series_col = header.index("series") if typed else None
    spelling_col = header.index("raw_doi_spelling") if typed else None
    extra = [] if typed else ["registered_article_doi", "registered_attribution_role",
                              "registered_source_sha256", "effective_doi_after_registration"]
    require(set(header).isdisjoint(extra), "registered item columns already present")
    seen = set()
    assigned = 0
    for i, line in enumerate(rows):
        cells = line.split("\t")
        require(len(cells) == len(header), "position row width differs from header")
        pointer = cells[pointer_col]
        effective = cells[doi_col]
        if pointer in targets:
            require(pointer not in seen, "duplicate target pointer")
            require(cells[pmid_col] == pmid and cells[record_col] == targets[pointer]
                    and cells[role_col] == "bibliography" and not effective,
                    f"expected unassigned bibliography position at {pointer}")
            seen.add(pointer)
            effective = doi
            if typed:
                require(cells[series_col] == "pmid_item" and not cells[spelling_col],
                        f"expected native PMID and empty literal DOI at {pointer}")
                cells[doi_col] = doi
            else:
                cells.extend([doi, role, digest, effective])
        elif not typed:
            cells.extend(["", "", "", effective])
        assigned += bool(effective) and (not typed or cells[series_col] == "pmid_item")
        rows[i] = "\t".join(cells)
    require(seen == set(targets), "missing target bibliography position")
    name = "typed-positions.tsv.gz" if typed else "item-attributions.tsv.gz"
    write_table(directory, name, header + extra, rows)
    return len(rows), assigned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("works", "items", "typed", "evidence", "output"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--evidence-sha256", required=True)
    parser.add_argument("--pilot-pointer")
    args = parser.parse_args()
    raw = args.evidence.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(digest == args.evidence_sha256, "source projection digest mismatch")
    data = json.loads(raw)
    work = data["work"]
    doi, pmid, role = (work[key] for key in ("article_doi", "pmid", "attribution_role"))
    require(doi.startswith("10.") and "/" in doi and pmid.isdecimal() and role,
            "incomplete registered article identity")
    require(all(c not in doi + role for c in "\t\r\n"), "invalid TSV value")
    targets = {}
    for entry in data["native_bibliography"]:
        pointer = entry["item_pointer"]
        require(pointer not in targets, "source repeats a bibliography pointer")
        targets[pointer] = str(entry["bacdive_id"])
    require(targets, "empty native bibliography source")
    if args.pilot_pointer:
        targets = {args.pilot_pointer: targets[args.pilot_pointer]}
    require(not args.output.exists(), "output already exists")
    with TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp) / "successor"
        staging.mkdir()
        keys = extend_works(args.works, staging, doi, pmid, role, digest, len(targets))
        items, assigned = extend_positions(args.items, staging, targets, doi, pmid,
                                           role, digest, typed=False)
        typed_rows, typed_assigned = extend_positions(args.typed, staging, targets, doi,
                                                      pmid, role, digest, typed=True)
        require(assigned == typed_assigned, "effective DOI counts disagree across streams")
        receipt = {"doi": doi, "pmid": pmid, "source_sha256": digest, "targets": targets,
                   "work_keys": keys, "typed_positions": typed_rows, "pmid_only_items": items,
                   "assigned_pmid_only_items": assigned, "unassigned_pmid_only_items": items - assigned}
        (staging / "summary.json").write_text(json.dumps(receipt, indent=2) + "\n")
        staging.rename(args.output)


if __name__ == "__main__":
    main()
