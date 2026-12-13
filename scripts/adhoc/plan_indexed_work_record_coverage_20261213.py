"""Plan BacDive paper and record coverage from sealed field evidence, 2026-12-13.

Reads a physical census, compulsory-original plan, DOI coverage, and verified DOI
aliases. Writes physical witnesses, a maximum-matching certificate and counts.
"""
import argparse
import csv
import gzip
import json
import tempfile
from collections import Counter
from pathlib import Path

from compare_field_witness_groups_20261213 import census_rows, file_hash, identity, require, rows
from count_remaining_field_pairs_20261213 import QUALIFICATION_FLAGS
from match_field_witnesses_to_records_20261213 import (
    matching,
    read_records,
    sealed_inputs,
    write_table,
)

ALIAS_SHA = "962d0db456a8d6f6113c83a582d597f60c3e4a3381cb398e7074b1164b4933da"


def field_counts(path, census_witnesses, totals):
    expected = {}
    for row in census_witnesses:
        if row["scope"] == "all_keys":
            key = row["doi"]
            require(key and key not in expected, "Empty or repeated census DOI")
            expected[key] = tuple(int(row[col]) for col in
                                  ("indexed_pairs", "sole_or_all_pairs", "already_enrolled_pairs"))
    counts = {}
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for key, candidates, qualified, enrolled in csv.reader(stream, delimiter="\t"):
            candidates, qualified, enrolled = int(candidates), int(qualified), int(enrolled)
            require(key not in counts and 0 <= enrolled <= qualified <= candidates,
                    "Invalid or repeated field count")
            require(expected.get(key) == (candidates, qualified, enrolled),
                    f"Field counts differ from census witnesses: {key}")
            counts[key] = (qualified, enrolled)
    require(counts.keys() == expected.keys(), "Field key roster differs from census witnesses")
    indexed = sum(candidate_count for candidate_count, _, _ in expected.values())
    qualified = sum(pair_count for pair_count, _ in counts.values())
    enrolled = sum(inside for _, inside in counts.values())
    require(totals == dict(doi_keys=len(counts), indexed_pairs=indexed, qualifying_pairs=qualified,
                           in_census=enrolled, outside_census=qualified - enrolled),
            "Coverage summary differs from census witnesses")
    return counts


def strict_cases(path, census, aliases, roster):
    result = set()
    seen = set()
    with path.open(encoding="utf-8") as stream:
        for number, key, work, occurrence, digest, _, label, strict in csv.reader(stream, delimiter="\t"):
            ordinal = int(number)
            require(census.get(ordinal) == (occurrence, digest), "Wrong classified census identity")
            require(key in roster, "Classified DOI is absent from the field roster")
            require(work == aliases.get(key, key), "Case and verified work aliases disagree")
            require(label in QUALIFICATION_FLAGS and strict == str(QUALIFICATION_FLAGS[label]),
                    f"Invalid case qualification and flag: {ordinal}, {key}, {label}, {strict}")
            require((ordinal, key) not in seen, "Repeated individual field classification")
            seen.add((ordinal, key))
            if strict == "1":
                result.add((ordinal, key))
    return result


def checked_record_choices(plan_rows, field_rows, needed, native_ids, census):
    """Replay the compulsory planner's first-ordinal choice and native-record fallbacks."""
    occurrence_ordinals = {}
    fallback_records = {}
    for ordinal, (occurrence, _) in census.items():
        require(occurrence not in occurrence_ordinals, "Repeated census occurrence")
        occurrence_ordinals[occurrence] = ordinal
    for record, (ordinal, occurrence, _) in needed.items():
        require(ordinal not in census and ordinal not in fallback_records
                and occurrence not in occurrence_ordinals, "Repeated or enrolled native fallback")
        fallback_records[ordinal] = record
        occurrence_ordinals[occurrence] = ordinal

    first = {}
    for row in field_rows:
        triple = identity(row)
        ordinal, occurrence, _ = triple
        record = int(row["bacdive_id"])
        require(record in native_ids and ordinal not in census, "Invalid compulsory record route")
        require(occurrence_ordinals.setdefault(occurrence, ordinal) == ordinal,
                "Compulsory occurrence maps to a different ordinal")
        if ordinal in fallback_records:
            require(fallback_records[ordinal] == record and needed[record] == triple,
                    "Compulsory route differs from native fallback identity")
        if record in needed and (record not in first or ordinal < first[record][0]):
            first[record] = triple

    selected = {}
    for row in plan_rows:
        record = int(row["bacdive_id"])
        require(record in needed and record not in selected, "Unexpected or repeated missing record")
        role = "compulsory" if record in first else "additional"
        triple = identity(row)
        require(row["role"] == role and triple == first.get(record, needed[record]),
                f"Record role or physical representative differs from source: {record}")
        selected[record] = triple
    require(selected.keys() == needed.keys(), "Incomplete missing record set")
    return selected


def solve(counts, aliases, extra, field_rows, missing_records, census, only):
    outside = Counter()
    missing = {aliases.get(key, key) for key, (qualified, _) in counts.items() if qualified}
    covered = {aliases.get(key, key) for key, (_, enrolled) in counts.items() if enrolled}
    missing -= covered | {aliases.get(key, key) for key in extra}
    if only is not None:
        require(only in missing, "Pilot must name an uncovered identifier in this unit")
        missing = {only}
    graph = {work: {} for work in missing}
    first = {}
    seen = set()
    for row in field_rows:
        triple = identity(row)
        ordinal = triple[0]
        require(ordinal not in seen and ordinal not in census, "Repeated or enrolled outside ordinal")
        seen.add(ordinal)
        require(row["bacdive_id"] and not row["alternative_record_ids"] and row["accepted_routes"],
                "A qualifying original lacks a unique supported source record")
        record = int(row["bacdive_id"])
        keys = row["strict_dois"].split("|")
        require(len(keys) == len(set(keys)) and all(k in counts for k in keys), "Unexpected field keys")
        outside.update(keys)
        units = {aliases.get(key, key) for key in keys} & missing
        require(len(units) <= 1, "Original covers several outstanding units; matching is insufficient")
        for work in units:
            first.setdefault(work, triple)
            if record in missing_records:
                graph[work].setdefault(record, triple)
    require(all(outside[key] == total - enrolled for key, (total, enrolled) in counts.items()),
            "Compulsory physical witnesses differ from the bound DOI table")
    require(first.keys() == missing, "Missing qualifying physical witness")

    paired, left_cover, right_cover = matching(graph)
    chosen = {w: graph[w][paired[w]] if w in paired else first[w] for w in sorted(missing)}
    # Even an unmatched work's chosen edge can cover a record already represented by the matching.
    record_choices = {r: chosen[w] for w, r in paired.items()}
    records = missing_records if only is None else {r: missing_records[r] for r in graph[only]}
    for r, triple in records.items():
        record_choices.setdefault(r, triple)
    minimum = len(missing) + len(records) - len(paired)
    choices = set(chosen.values()) | set(record_choices.values())
    require(len(choices) == len({t[0] for t in choices}) == minimum, "Physical construction differs")
    return chosen, record_choices, paired, left_cover, right_cover, sum(map(len, graph.values()))


def run(args, stage):
    # These older plan manifests prefix their relative member names with "./".
    plan = sealed_inputs(args.plan, args.plan_sha256)
    coverage = sealed_inputs(args.coverage, args.coverage_sha256)
    member = sealed_inputs(args.census, args.census_sha256)
    summary = json.loads(plan("./compulsory-full/summary.json").read_text())
    size = summary["census_originals"]
    field = json.loads(coverage(f"full-{size}.json").read_text())
    require(summary["census_sha256"] == field["handoff_sha256"] == args.census_sha256
            and field["census_originals"] == size and field["only_doi"] is None
            and summary["only_ordinal"] is None, "Different or partial source cutoffs")
    _, census = census_rows(member(f"distinct-{size}.tsv"))
    require(len(census) == size, "Wrong census size")
    require(file_hash(args.aliases) == ALIAS_SHA, "Unrecognized work alias evidence")
    aliases = {r["literal_key"]: r["acquisition_work"] for r in rows(args.aliases)}
    counts = field_counts(coverage(f"all-keys-{size}.tsv.gz"),
                          rows(member("field/full/work-witnesses.tsv.gz")), field["totals"])
    case_pairs = strict_cases(member(f"citation/direct-classification-{size}.tsv"), census, aliases, counts)
    empirical = Counter(k for _, k in case_pairs)
    require(all(empirical[k] >= enrolled for k, (_, enrolled) in counts.items())
            and empirical.keys() <= counts.keys(), "Individual witness counts inconsistent with field coverage")
    baseline = {int(r["ordinal"]): (r["occurrence_id"], r["row_sha256"])
                for r in rows(member("chosen.tsv"))}
    needed, _, native, _ = read_records(member("full/records.tsv"), census, baseline)
    require(len(needed) == summary["missing_native_records"] and len(native) == summary["native_records"],
            "Compulsory and census native record counts differ")
    field_path = plan("./compulsory-full/compulsory.tsv.gz")
    records = checked_record_choices(rows(plan("./compulsory-full/records.tsv")), rows(field_path),
                                     needed, {record for record, _, _ in native.values()}, census)
    chosen, record_choices, paired, left, right, edges = solve(
        counts, {} if args.unit == "doi-key" else aliases,
        empirical.keys() if args.unit == "case-supported-work" else set(),
        rows(field_path), records, census, args.only,
    )
    write_table(stage / "work-witnesses.tsv", ("identifier", "ordinal", "occurrence_id", "row_sha256"),
                ((w, *t) for w, t in chosen.items()))
    write_table(stage / "record-witnesses.tsv", ("bacdive_id", "ordinal", "occurrence_id", "row_sha256"),
                ((r, *t) for r, t in sorted(record_choices.items())))
    write_table(stage / "matching.tsv", ("identifier", "bacdive_id", "ordinal"),
                ((w, r, chosen[w][0]) for w, r in sorted(paired.items())))
    write_table(stage / "cover.tsv", ("side", "identifier"),
                [("work", w) for w in sorted(left)] + [("record", r) for r in sorted(right)])
    report = dict(unit=args.unit, only=args.only, census=size, census_sha256=args.census_sha256,
                  plan_sha256=args.plan_sha256, coverage_sha256=args.coverage_sha256,
                  alias_sha256=ALIAS_SHA, obligations=len(chosen), missing_records=len(record_choices),
                  eligible_work_record_links=edges, maximum_overlap=len(paired),
                  minimum_originals=len(chosen) + len(record_choices) - len(paired),
                  scope="All proven unique record routes in the sealed compulsory plan. "
                        "The pilot limits the record obligations to those adjacent to its selected work.")
    (stage / "summary.json").write_text(json.dumps(report, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "coverage", "census"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--aliases", type=Path, required=True)
    parser.add_argument("--unit", choices=("doi-key", "indexed-work", "case-supported-work"), required=True)
    parser.add_argument("--only", help="Run a single uncovered DOI key or indexed work as a pilot")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(not args.output.exists(), "Output already exists")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        run(args, stage)
        stage.rename(args.output)


if __name__ == "__main__":
    main()

