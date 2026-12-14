"""List Figshare article evidence for each BacDive compilation occurrence, December 14, 2026.

EdgeMech coverage audit. Inputs are the private, dated worksheets and frozen physical
lookup under --evidence. Writes a TSV to stdout. Use --ordinal for a single-row replay.
"""

import argparse
import csv
import gzip
import hashlib
import shutil
import sys
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

BASE = "bacdive-compilation-article-field-1135-20261214/full/occurrences.tsv"
EARLY = "bacdive-figshare-type-publication-cells-1139-20261214/adjudicated/full/dataset-works.tsv"
LATE = "unlinked-figshare-reconciliation-1142-20261214/full-final/originals.tsv"
ADDITIONAL = "figshare-incremental-citation-reach-1144-20261214/full/issued/originals.tsv"
HELD = "figshare-held-article-coordinate-reconstruction-1184-20261214/issued/DISPOSITIONS.tsv"
PRIOR = "compiler-and-native-original-work-reach-1137-20261214/full/original-work-pairs.tsv.gz"
ALIASES = "compiler-origin-work-readings-1137-20261214/publisher-equivalences.tsv"
STANDARD = "all-field-work-reading-1138-20261214/all-indexed-works.tsv"
LOOKUP = "release-citation-lookup-1185-20261214/full/citations.duckdb"
PINS = {
    BASE: "281cbda3027e4c2ec4f6da13cedd5a94a3caf9b6093049cadd89071f4b3dae84",
    EARLY: "06afb110c834df3e1678b6fbead0cb303e1176e5746b7ca448d6d9501acf6060",
    LATE: "89e8652abb4f92dc4367da2cb8372751e1adfbaf95852a74920b03f34f9bf92e",
    ADDITIONAL: "25e0118d8a0a188036eb9df7a9d2d5e9b7afaf62b8cf3e4743fb7023d6b4f5c9",
    HELD: "6fbafedb39a5e58fbbc2ea256ce83c22db49d058c5112f07d90267068a237a92",
    PRIOR: "8deebfa53fd9062b6ae2718b6a6af98046c98ab6b9cc68763555931d4a05069c",
    ALIASES: "b64bf385922df95e024985dd61329630fabe21534b5313e41675afc038a1267e",
    STANDARD: "b1d6f94c931f61c3861d1ed15b9a4c78fca7e175e334f2f8fd4c33a0cecd391e",
    LOOKUP: "9041834507dd352b0525064a660a5d3fad5222a7c2e49d22877253ae5da3dd31",
}
COMPILER = "10.1128/msphere.00237-17"
OPEN = "type_paper_and_sibling_lead_page_conflicts"


def rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def identity(row):
    return int(row["ordinal"]), row["occurrence_id"], row["row_sha256"]


def article(base, late, early, additions, holds):
    """Resolve the *cited* paper separately from the type paper or literal DOI cell."""
    original = identity(base)
    row = base["dataset_row"]
    if row:
        cell = base["dataset_article_cell"]
        cohort = "originally_linked"
    else:
        link = late[original]
        row, cell = link["dataset_row"], link["secondary_article_cell"]
        if not row:
            return "row_unresolved", "", "", "row_unresolved", "", ""
        cohort = "additional_on_previous_row" if row in early else "additional_on_new_row"
    if row in early:
        evidence = early[row]
        if cell != evidence["original_article_cell"]:
            raise ValueError(f"Deposited article cell mismatch at {original[0]}")
        return cohort, row, cell, evidence["result"], evidence["validated_publication_doi"], ""
    evidence = additions[original]
    if (row, cell) != (evidence["dataset_row"], evidence["source_cell"]):
        raise ValueError(f"Incremental article cell mismatch at {original[0]}")
    correction = holds.get(row)
    if correction is None:
        if not evidence["cited_work"]:
            raise ValueError(f"Missing disposition for {row}")
        return cohort, row, cell, evidence["relationship"], evidence["cited_work"], ""
    if (
        str(original[0]) not in correction["originals"].split(",")
        or correction["deposited_article_cell"] != cell
        or evidence["cited_work"]
        or correction["article_doi"] != evidence["type_work"]
    ):
        raise ValueError(f"Different correction scope for {original[0]}")
    reason = correction["interpretation"]
    doi = correction["article_doi"]
    if reason == OPEN:
        return cohort, row, cell, reason, "", doi
    if reason not in {"article_identified_by_page_strain_and_sister_row", "reconstructed_spelling"}:
        raise ValueError(f"Unsupported article disposition for {row}: {reason}")
    return cohort, row, cell, reason, doi, ""


def citation_roles(cell, interpretation, identified, known_keys, canonical):
    """Keep the two authenticated foreign articles on the literal-citation route."""
    whole_cell = cell.strip().lower()
    roster_match = canonical(whole_cell) if whole_cell in known_keys else ""
    if interpretation == "different_article_printed":
        if not roster_match or not identified or roster_match == identified:
            raise ValueError(
                "Expected two distinct registered articles for a deposited miscitation"
            )
        return roster_match, roster_match
    return roster_match, identified


@contextmanager
def verified_sources(root, pins):
    """Keep the exact verified input files available to both text and database readers."""
    with TemporaryDirectory(prefix="edgemech-citation-read-") as directory:
        snapshot = Path(directory)
        for name, expected in pins.items():
            target = snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with (root / name).open("rb") as source, target.open("xb+") as copy:
                shutil.copyfileobj(source, copy)
                copy.seek(0)
                if hashlib.file_digest(copy, "sha256").hexdigest() != expected:
                    raise ValueError(f"Source checksum mismatch: {name}")
        yield snapshot


def worksheet(root, ordinal):
    with verified_sources(root, PINS) as snapshot:
        yield from verified_worksheet(snapshot, ordinal)


def verified_worksheet(root, ordinal):
    base = {int(r["ordinal"]): r for r in rows(root / BASE)}
    if ordinal is not None:
        base = {ordinal: base[ordinal]}
    early = {r["dataset_row"]: r for r in rows(root / EARLY)}
    late = {identity(r): r for r in rows(root / LATE)}
    additions = {identity(r): r for r in rows(root / ADDITIONAL)}
    holds = {r["dataset_row"]: r for r in rows(root / HELD)}
    prior = {(identity(r), r["publication_work"]): r["source_routes"] for r in rows(root / PRIOR)}
    aliases = {r["standard_work"]: r["publication_work"] for r in rows(root / ALIASES)}
    literal = {}
    for item in rows(root / STANDARD):
        work = item["work"]
        for key in (work, *item["literal_dois"].split("|")):
            if key and literal.setdefault(key, work) != work:
                raise ValueError(f"Conflicting indexed works for {key}")

    def canonical(identifier):
        standard = literal.get(identifier, identifier)
        return aliases.get(standard, standard)

    native = defaultdict(list)
    fields = defaultdict(set)
    records = defaultdict(set)
    with duckdb.connect(str(root / LOOKUP), read_only=True) as db:
        db.execute(
            "create temp table chosen as select unnest(?::integer[]) as ordinal", [list(base)]
        )
        status = dict(
            db.execute(
                "select ordinal,status from ordinal_status join chosen using(ordinal)"
            ).fetchall()
        )
        for n, occ, rec in db.execute(
            "select ordinal,occurrence_id,bacdive_id from record_locators join chosen using(ordinal)"
        ).fetchall():
            if base[n]["occurrence_id"] != occ:
                raise ValueError(f"Record locator identity mismatch for {n}")
            records[n].add(rec)
        for n, occ, sha, work in db.execute(
            "select ordinal,occurrence_id,row_sha256,indexed_work from field_citations join chosen using(ordinal)"
        ).fetchall():
            if identity(base[n]) != (n, occ, sha):
                raise ValueError(f"Field identity mismatch for {n}")
            fields[n].add(canonical(work))
        for (
            n,
            work,
            line,
        ) in db.execute("""select distinct ordinal,indexed_work,data_line from chosen
                join record_locators using(ordinal) join native_positions using(bacdive_id)
                where indexed_work <> '' order by ordinal,data_line""").fetchall():
            native[n, canonical(work)].append(str(line))
    for n, r in sorted(base.items()):
        if (
            status[n] & 3 != 3
            or not records[n]
            or (COMPILER in fields[n]) != bool(int(r["compiler_qualified"]))
        ):
            raise ValueError(f"Compiler source or physical scope mismatch for {n}")
        cohort, row, cell, reason, identified, candidate = article(r, late, early, additions, holds)
        identified = canonical(identified)
        cell_work, cited = citation_roles(cell, reason, identified, literal, canonical)
        followup = late.get(identity(r), {})
        yield dict(
            ordinal=n,
            occurrence_id=r["occurrence_id"],
            row_sha256=r["row_sha256"],
            status_1185=status[n],
            family=r["family"],
            dataset_row=row,
            linkage=cohort,
            bacdive_ids="|".join(map(str, sorted(records[n]))),
            field_pointers=r["compiler_field_pointers"],
            compiler_work=COMPILER,
            compiler_qualified=r["compiler_qualified"],
            compiler_conditional=r["compiler_conditional"],
            original_source_disposition=r["source_disposition"],
            additional_row_evidence=followup.get("identity_result", ""),
            additional_field_comparison=followup.get("field_comparison", ""),
            deposited_article_cell=cell,
            interpretation=reason,
            whole_cell_roster_work=cell_work,
            dataset_citation_work=cited,
            independently_identified_article_work=identified,
            candidate_only=candidate,
            citation_native_lines="|".join(native[n, cited]),
            citation_prior_compiler_routes=prior.get((identity(r), cited), ""),
            citation_field_qualified=int(cited in fields[n]) if cited else "",
            identified_native_lines="|".join(native[n, identified]),
            identified_prior_compiler_routes=prior.get((identity(r), identified), ""),
            identified_field_qualified=int(identified in fields[n]) if identified else "",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    result = list(worksheet(args.evidence, args.ordinal))
    writer = csv.DictWriter(sys.stdout, fieldnames=result[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)
