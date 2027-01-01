"""Replay #321's DOI/field comparison from read-only source indexes, 2026-12-12.
Inputs are a gzipped record roster, two SQLite sources, a catalogue TSV and the
reported TSV. Write verified row counts and the strict-upgrade digest to stdout.
"""

import argparse
import csv
import gzip
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import ExitStack, closing
from itertools import zip_longest
from pathlib import Path

POSITIONS = {"single_matching_field", "all_matching_fields", "some_matching_fields"}
LOOKUP = """
    SELECT occurrence_id, row_sha256, family, qualification, sole_or_all
    FROM lookup WHERE ordinal=? AND doi=?
"""
ALTERNATIVES = """
    SELECT w.doi, o.record_index, o.ordinal, o.occurrence_id, o.row_sha256,
           w.support, w.witnesses
    FROM works w JOIN originals o ON o.ordinal=w.ordinal WHERE w.doi=?
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_row(row, report, fields, catalogue, positions):
    doi = row["doi"]
    ordinal = int(row["physical_ordinal"])
    idx = int(row["raw_record_index"])
    key = (ordinal, doi)
    source_identity = positions.execute(
        "SELECT record_index, occurrence_id, row_sha256 FROM originals WHERE ordinal=?", (ordinal,)
    ).fetchone()
    if source_identity:
        require(
            source_identity == (idx, row["occurrence_id"], row["row_sha256"]),
            f"Selected record conflicts with the position index for {key}",
        )
    fixed = dict(
        doi=doi,
        bacdive_id=row["bacdive_id"],
        raw_record_index=str(idx),
        route=row["route"],
        selected_ordinal=str(ordinal),
        occurrence_id=row["occurrence_id"],
        row_sha256=row["row_sha256"],
    )
    exact = fields.execute(LOOKUP, key).fetchone()
    if key in catalogue:
        require(exact is None, f"Overlapping exact sources for {key}")
        exact = catalogue[key]
    if exact:
        require(
            tuple(exact[:2]) == (row["occurrence_id"], row["row_sha256"]),
            f"Wrong exact identity for {key}",
        )
    family, qualification, qualified = exact[2:] if exact else ("", "", "")
    fixed.update(
        exact_source=family, exact_qualification=qualification, exact_sole_or_all=str(qualified)
    )

    candidates = []
    for literal, index, other, occ, digest, support, evidence in positions.execute(
        ALTERNATIVES, (doi,)
    ):
        if index != idx or other == ordinal:
            continue
        require(literal == doi, f"Alternate literal DOI differs for {key}")
        extent = json.loads(evidence).get("position_extent", support)
        match = fields.execute(LOOKUP, (other, doi)).fetchone()
        require(
            match and match[:4] == (occ, digest, "nonliteral DOI", extent),
            f"Invalid alternative for {key}/{other}",
        )
        candidates.append((match[4], extent in POSITIONS, other, occ, digest, extent))
    alt = min(candidates, key=lambda v: (-v[0], -v[1], v[2])) if candidates else None
    other, occ, digest, extent, score = (
        (alt[2], alt[3], alt[4], alt[5], alt[0]) if alt else ("",) * 5
    )
    fixed.update(
        alternative_ordinal=str(other),
        alternative_occurrence_id=occ,
        alternative_row_sha256=digest,
        alternative_qualification=extent,
        alternative_sole_or_all=str(score),
    )
    require(
        fixed == report,
        f"Reported selection differs for {key}: "
        f"{[name for name in fixed if fixed[name] != report.get(name)]}",
    )

    if qualified == 1:
        current = "sole or all"
    elif qualification in {"outside_physically_mapped_population", "unresolved_source_position"}:
        current = "release DOI only"
    else:
        current = "partial or possible" if exact else "no indexed pair"
    alternative = (
        "no indexed alternative" if not alt else ("sole or all" if score else "partial or possible")
    )
    return current, alternative, len(candidates), source_identity is not None


def run(args):
    require(args.doi is None or args.doi.strip(), "Empty pilot DOI")
    totals = Counter()
    counts = Counter()
    stronger = hashlib.sha256()
    control = None
    with ExitStack() as files:

        def tsv(path):
            stream = gzip.open(path, "rt") if path.suffix == ".gz" else path.open()
            return csv.DictReader(files.enter_context(stream), delimiter="\t")

        def database(path):
            return files.enter_context(
                closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))
            )

        fields = database(args.fields)
        positions = database(args.positions)
        catalogue = {}
        for r in tsv(args.catalogue):
            key = (int(r["ordinal"]), r["doi"])
            require(key not in catalogue, f"Duplicate catalogue entry for {key}")
            q = r["attribution"]
            require(
                q in {"unique_source_field", "alternative_fields_different_numbered_sources"},
                f"Unknown attribution {q}",
            )
            catalogue[key] = (
                r["occurrence_id"],
                r["row_sha256"],
                "catalogue level one",
                q,
                int(q == "unique_source_field"),
            )
        previous = ""
        for row, report in zip_longest(tsv(args.roster), tsv(args.report)):
            require(
                row and report and row["doi"] == report["doi"], "DOI stream length or order differs"
            )
            doi = row["doi"]
            require(doi > previous, f"Unsorted or duplicate DOI {doi}")
            previous = doi
            if args.doi and doi != args.doi:
                continue
            current, alternative, n, indexed = checked_row(
                row, report, fields, catalogue, positions
            )
            totals[(row["route"], current, alternative)] += 1
            counts["keys"] += 1
            counts["selected_keys_in_position_originals"] += int(indexed)
            counts["eligible_alternative_pairs"] += n
            counts["keys_with_alternatives"] += int(n > 0)
            if current != "sole or all" and alternative == "sole or all":
                counts["strict_upgrades"] += 1
                stronger.update(
                    (
                        "\t".join(
                            (
                                doi,
                                row["raw_record_index"],
                                row["physical_ordinal"],
                                report["alternative_ordinal"],
                            )
                        )
                        + "\n"
                    ).encode()
                )
            if args.doi:
                control = dict(report, eligible_alternative_pairs=n)
    require(counts["keys"] > 0, "Empty selection")
    return {
        "counts": counts,
        "categories": [list(k) + [v] for k, v in sorted(totals.items())],
        "upgrade_identity_stream_sha256": stronger.hexdigest(),
        "control": control,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("roster", "report", "fields", "positions", "catalogue"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--doi", help="Verify one DOI through the same path as a full run")
    print(json.dumps(run(parser.parse_args()), indent=2, sort_keys=True))
