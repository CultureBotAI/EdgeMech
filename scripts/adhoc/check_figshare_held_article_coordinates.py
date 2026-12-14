"""Compare held Figshare article strings with retained IJSEM issue coordinates.

Inputs: frozen compilation, increment and Europe PMC MED pages under --evidence.
Output: a bibliographic evidence report. EdgeMech citation review, 2026-12-14.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import defaultdict
from pathlib import Path

DATA = (
    "gram-opposition-field-references-20261210/IJSEM_pheno_db_v1.0.txt",
    "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26",
)
ROWS = (
    "figshare-incremental-publication-identities-1142-20261214/full/dataset-rows.tsv",
    "cdc564b04349120826291cfad664e95d01fb0f9df2a4c7de27e20d91f45072b5",
)
EDGES = (
    "figshare-incremental-citation-reach-1144-20261214/full/issued/originals.tsv",
    "25e0118d8a0a188036eb9df7a9d2d5e9b7afaf62b8cf3e4743fb7023d6b4f5c9",
)
MANIFESTS = [
    (
        "compiler-med-abstract-access-20261210/CORE.sha256",
        "480cd102e8204da5430c1b596c4db5c4ebd3bf3c6351332a909d7f57d5eb42fd",
    ),
    (
        "bacdive-residual-med-abstracts-20261210/CORE-PAGES.sha256",
        "869699710f7366d1afd8f21a9ad638dfe12039be311a6357b1e8ef89b7faea1c",
    ),
    (
        "bacdive-field-med-abstracts-20261210/CORE.sha256",
        "daa9b4cfea048c3d813b549e30668819101b1590c16cfb2a8bf4e34c32f7ab41",
    ),
]
HELD = {
    "different_literal_no_own_doi_in_three_med_collections",
    "unparsed_spelling_without_exact_doi_token",
    "no_article_identifier_in_cell",
}


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Input digest mismatch for {path}")
    return raw


def rows(root, spec, encoding="utf-8"):
    raw = checked(root / spec[0], spec[1]).decode(encoding)
    return list(csv.DictReader(io.StringIO(raw, newline=""), delimiter="\t"))


def insertion(raw, canonical):
    """Report the first exact single insertion of up to three characters."""
    size = len(canonical) - len(raw)
    if not 1 <= size <= 3:
        return None
    for i in range(len(raw) + 1):
        if canonical[:i] + canonical[i + size :] == raw:
            return {"offset": i, "text": canonical[i : i + size]}
    return None


def candidates(root, targets):
    wanted = {(r["year"], r["first_page"]) for r in targets}
    reported = {r["raw_cell"].strip().lower() for r in targets}
    by_coordinate = defaultdict(list)
    raw_doi_hits = defaultdict(set)
    pages = 0
    for manifest, pin in MANIFESTS:
        for entry in checked(root / manifest, pin).decode().splitlines():
            sha, rel = entry.split(None, 1)
            if not rel.startswith("responses/") or not rel.endswith(".json"):
                continue
            page = Path(manifest).parent / rel
            records = json.loads(checked(root / page, sha))["resultList"]["result"]
            pages += 1
            for index, record in enumerate(records):
                if record.get("source") != "MED":
                    continue
                pmid = str(record["id"])
                doi = (record.get("doi") or "").lower()
                if doi in reported:
                    raw_doi_hits[doi].add(pmid)
                journal = record.get("journalInfo") or {}
                if (journal.get("journal") or {}).get("nlmid") != "100899600":
                    continue
                first = re.split(r"[-–]", record.get("pageInfo") or "")[0].strip()
                coord = (str(journal.get("yearOfPublication") or ""), first)
                if coord in wanted:
                    by_coordinate[coord].append(
                        dict(
                            pmid=pmid,
                            doi=doi,
                            title=record["title"],
                            volume=journal.get("volume"),
                            pages=record["pageInfo"],
                            file=str(page),
                            sha256=sha,
                            member=index,
                        )
                    )
    return by_coordinate, raw_doi_hits, pages


def bibliographic_match(target, at_page):
    identities = {(c["pmid"], c["doi"]) for c in at_page}
    if len(identities) != 1:
        return False
    pmid, doi = next(iter(identities))
    if not doi or doi != target["type_publication_doi"]:
        return False
    species = r"(?<!\w)" + re.escape(target["species"]) + r"(?!\w)"
    if not any(re.search(species, c["title"], flags=re.I) for c in at_page):
        return False
    return any(
        str(w["pmid"]) == pmid
        and doi in w["doi"]
        and w["exact"]
        and w["shared_deposits"]
        and w["year_matches"]
        and w["first_page_matches"]
        for w in json.loads(target["witnesses"])
    )


def compare(root, only):
    raw_rows = rows(root, DATA, "latin-1")
    targets = [r for r in rows(root, ROWS) if r["relationship"] in HELD]
    if only is not None:
        targets = [r for r in targets if int(r["dataset_row"]) == only]
        if not targets:
            raise ValueError("The selected row is outside the held set")
    by_coordinate, raw_doi_hits, pages = candidates(root, targets)
    edges = defaultdict(list)
    for edge in rows(root, EDGES):
        edges[edge["dataset_row"]].append(edge)
    result = []
    for target in targets:
        number = int(target["dataset_row"])
        raw = raw_rows[number - 1]
        cell = raw["article doi"]
        coord = (raw["IJSEM year"].strip(), raw["article first page"].strip())
        if (cell, *coord) != (target["raw_cell"], target["year"], target["first_page"]):
            raise ValueError(f"Source coordinates differ on row {number}")
        at_page = by_coordinate[coord]
        witnesses = json.loads(target["witnesses"])
        type_doi = target["type_publication_doi"]
        edit = insertion(cell.strip().lower(), type_doi)
        literal_hits = sorted(raw_doi_hits[cell.strip().lower()])
        inferred = edit is not None and not literal_hits and bibliographic_match(target, at_page)
        other = [
            i
            for i, r in enumerate(raw_rows, 1)
            if i != number
            and (r["IJSEM year"].strip(), r["article first page"].strip()) == coord
            and r["article doi"].strip().lower() == type_doi
        ]
        physical = edges[str(number)]
        if len(physical) != len({r["ordinal"] for r in physical}) or len(physical) != int(
            target["physical_originals"]
        ):
            raise ValueError(f"Physical membership differs for row {number}")
        for edge in physical:
            if (
                edge["source_cell"] != cell
                or edge["type_publication_doi"] != type_doi
                or edge["cited_work"]
            ):
                raise ValueError(f"Unexpected prior citation classification on {edge['ordinal']}")
        result.append(
            dict(
                dataset_row=number,
                species=target["species"],
                reported=cell,
                journal_nlm_id="100899600",
                year=coord[0],
                first_page=coord[1],
                dated_type_doi=type_doi,
                candidate_articles=at_page,
                authority_witnesses=witnesses,
                raw_doi_matches_in_retained_med=literal_hits,
                single_insertion=edit,
                other_deposited_rows_same_page_and_type_doi=other,
                reconstructed_compilation_doi=type_doi if inferred else None,
                physical_originals=[
                    {
                        k: r[k]
                        for k in (
                            "ordinal",
                            "occurrence_id",
                            "row_sha256",
                            "type_native_positions",
                            "previous_type_routes",
                            "type_is_qualified_field",
                        )
                    }
                    for r in physical
                ],
            )
        )
    return {"med_response_pages": pages, "rows": result}


def write_report(path, report):
    """Expose a complete result exclusively, including on a concurrent retry."""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8") as out:
        json.dump(report, out, indent=2, ensure_ascii=False)
        out.write("\n")
        out.flush()
        os.fsync(out.fileno())
        os.link(out.name, path)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--row", type=int)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    report = compare(args.evidence, args.row)
    write_report(args.output, report)


if __name__ == "__main__":
    main()
