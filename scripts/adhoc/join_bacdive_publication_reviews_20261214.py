"""Join separately dated BacDive citation, publication and review records for PR 1832.

Inputs are private TSVs, the release status bitmap and their SHA-256 manifest.
Write one TSV to stdout. A --work selector runs the same join for one publication.
The literal-key output preserves the entire input reading record. December 14, 2026.
"""

import argparse
import csv
import gzip
import hashlib
import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from tempfile import SpooledTemporaryFile

from compiled_article_citations_20261214 import identity, rows, verified_sources

ROLES = {
    "work_map",
    "native_works",
    "work_reach",
    "source_pairs",
    "field_reading",
    "decisions",
    "status",
    "census",
}
VIEWS = {"combined": 4, "public_m5": 16, "registered_m5": 64}
WORK_COLUMNS = (
    "native_literal_keys",
    "native_literal_dois",
    *("strict_originals_on_" + view + "_census" for view in VIEWS),
    "strict_originals_with_confirmed_abstract",
    "strict_originals_with_confirmed_body_passage",
    *(view + "_documented_figshare_originals" for view in VIEWS),
    "figshare_originals_with_strict_same_work",
)


def publication_keys(work_map, native):
    """Return the publisher-normalized work of each indexed work and literal key."""
    standards = {}
    members = {}
    for row in work_map:
        work = row["publication_work"]
        if not work or work in members:
            raise ValueError(f"Missing or duplicate publication identity: {work}")
        members[work] = []
        indexed = row["standard_indexed_members"]
        if indexed:
            if "|" in indexed or indexed in standards:
                raise ValueError(f"Ambiguous indexed work: {indexed}")
            standards[indexed] = work
    keys = {}
    seen = set()
    for row in native:
        indexed = row["work"]
        if indexed in seen:
            raise ValueError(f"Repeated native work: {indexed}")
        work = standards[indexed]
        seen.add(indexed)
        literals = row["literal_dois"].split("|")
        if "" in literals or len(literals) != int(row["literal_keys"]):
            raise ValueError(f"Wrong DOI-key count for {indexed}")
        for key in literals:
            if key in keys:
                raise ValueError(f"Repeated literal DOI: {key}")
            keys[key] = work
            members[work].append(key)
    if seen != standards.keys():
        raise ValueError("The native work and publication registers disagree")
    return standards, keys, members


def census_identities(path):
    result = {}
    with path.open(newline="") as stream:
        for ordinal, occurrence, digest, _role in csv.reader(stream, delimiter="\t"):
            n = int(ordinal)
            if n in result:
                raise ValueError(f"Duplicate census original: {n}")
            result[n] = (occurrence, digest)
    return result


def status_for(bitmap, census, identity):
    ordinal, occurrence, digest = identity
    if not 1 <= ordinal <= len(bitmap) or bitmap[ordinal - 1] & 3 != 3:
        raise ValueError(f"Original outside the eligible non-subclass release: {ordinal}")
    status = bitmap[ordinal - 1]
    for child, parent in ((8, 4), (16, 4), (32, 16 | 8), (64, 16), (128, 64 | 32)):
        if status & child and status & parent != parent:
            raise ValueError(f"Inconsistent census membership bits on original {ordinal}")
    if bool(status & 4) != (ordinal in census) or (
        status & 4 and census[ordinal] != (occurrence, digest)
    ):
        raise ValueError(f"Different census identity on original {ordinal}")
    return status


def load_decisions(source, bitmap, census, standards, keys):
    """Index strictly attributed original/work pairs; merge repeated DOI spellings by identity."""
    decisions = {}
    for row in source:
        ordinal = int(row["ordinal"])
        identity = (ordinal, row["occurrence"], row["release_sha256"])
        status = status_for(bitmap, census, identity)
        if int(row["status_byte"]) != status or not status & 4:
            raise ValueError(f"Different review status on original {ordinal}")
        work = standards[row["indexed_work"]]
        if keys[row["literal_doi"]] != work:
            raise ValueError(f"Different literal and indexed work on original {ordinal}")
        if row["strict_table_status"] == "outside_strict_table":
            continue
        if row["strict_table_status"] != "strict":
            raise ValueError("Unknown direct decision category")
        key = (*identity, work)
        value = decisions.setdefault(key, {"status": status, "abstract": False, "body": False})
        value["abstract"] |= row["abstract_reading"] == "CONFIRMED_COMPLETE"
        value["body"] |= row["body_reading"] == "CONFIRMED_SELECTED_TEXT"
    return decisions


def field_rows(source, keys, selected):
    seen = set()
    for row in source:
        key = row["literal_doi"]
        if key in seen:
            raise ValueError(f"Repeated field-reading key: {key}")
        seen.add(key)
        work = keys[key]
        if selected is None or work == selected:
            yield {"publication_work": work, **row}
    if seen != keys.keys():
        raise ValueError("Field-reading and native DOI key sets differ")


def output_columns(paths, mode):
    source = {"works": "work_reach", "literal": "field_reading", "pairs": "source_pairs"}[mode]
    path = paths[source]
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        header = next(csv.reader(stream, delimiter="\t"))
    if mode == "literal":
        return ["publication_work", *header]
    if mode == "pairs":
        return [*header, "release_status_at_census", "strict_decision_on_same_work"]
    return [*header, *WORK_COLUMNS]


def emit(records, columns):
    # Some consistency checks require every row, including rows outside a DOI selector.
    with SpooledTemporaryFile(
        max_size=4 * 1024 * 1024, mode="w+", encoding="utf-8", newline=""
    ) as out:
        writer = csv.DictWriter(out, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in records:
            writer.writerow(row)
        out.seek(0)
        shutil.copyfileobj(out, sys.stdout)


def run(paths, mode, selected):
    standards, keys, members = publication_keys(
        rows(paths["work_map"]), rows(paths["native_works"])
    )
    if selected is not None and selected not in members:
        raise ValueError(f"Unknown publication: {selected}")
    if mode == "literal":
        yield from field_rows(rows(paths["field_reading"]), keys, selected)
        return

    bitmap = paths["status"].read_bytes()
    census = census_identities(paths["census"])
    decisions = load_decisions(rows(paths["decisions"]), bitmap, census, standards, keys)
    counts = defaultdict(lambda: defaultdict(int))
    for (*_, work), decision in decisions.items():
        for view, bit in VIEWS.items():
            if decision["status"] & bit:
                counts[work]["strict_originals_on_" + view + "_census"] += 1
        counts[work]["strict_originals_with_confirmed_abstract"] += int(decision["abstract"])
        counts[work]["strict_originals_with_confirmed_body_passage"] += int(decision["body"])
    seen = set()
    originals = {}
    for row in rows(paths["source_pairs"]):
        key = (*identity(row), row["work"])
        if originals.setdefault(key[0], key[1:3]) != key[1:3]:
            raise ValueError(f"Different Figshare occurrence or row digest on original {key[0]}")
        work = key[-1]
        if work not in members or key in seen:
            raise ValueError(f"Unknown or repeated Figshare original/work pair: {key}")
        seen.add(key)
        status = status_for(bitmap, census, key[:3])
        decision = decisions.get(key)
        flags = [
            row[col] for col in ("dataset_citation", "independently_identified", "candidate_only")
        ]
        if any(flag not in ("0", "1") for flag in flags):
            raise ValueError(f"Invalid Figshare role on {key}")
        cited, identified, candidate = [flag == "1" for flag in flags]
        supported = cited or identified
        if candidate == supported:
            raise ValueError(f"Conflicting or missing Figshare roles on {key}")
        for name, flag in (
            ("figshare_cited", cited),
            ("figshare_identified", identified),
            ("figshare_both_roles", cited and identified),
            ("figshare_candidate_only", candidate),
        ):
            counts[work][name] += int(flag)
        if supported:
            for view, bit in VIEWS.items():
                if status & bit:
                    counts[work][view + "_documented_figshare_originals"] += 1
            counts[work]["figshare_originals_with_strict_same_work"] += int(decision is not None)
        if mode == "pairs" and (selected is None or work == selected):
            yield {
                **row,
                "release_status_at_census": status,
                "strict_decision_on_same_work": int(decision is not None),
            }
    seen_works = set()
    for row in rows(paths["work_reach"]):
        work = row["work"]
        if work in seen_works or work not in members:
            raise ValueError(f"Unknown or duplicate work in the reach table: {work}")
        seen_works.add(work)
        for measure in (
            "figshare_cited",
            "figshare_identified",
            "figshare_both_roles",
            "figshare_candidate_only",
        ):
            if int(row[measure]) != counts[work][measure]:
                raise ValueError(f"Different Figshare total for {work}: {measure}")
        if mode == "works" and (selected is None or work == selected):
            yield {
                **row,
                "native_literal_keys": len(members[work]),
                "native_literal_dois": "|".join(members[work]),
                **{name: counts[work][name] for name in WORK_COLUMNS[2:]},
            }
    if seen_works != members.keys():
        raise ValueError("The work-reach and publication registers disagree")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--mode", choices=("works", "literal", "pairs"), default="works")
    parser.add_argument("--work")
    args = parser.parse_args()
    manifest = args.manifest.read_bytes()
    if hashlib.sha256(manifest).hexdigest() != args.sha256:
        raise ValueError("Different input manifest")
    files = json.loads(manifest)["files"]
    if files.keys() != ROLES:
        raise ValueError("Incomplete input roles")
    pins = {}
    for item in files.values():
        path = Path(item["path"])
        if path.is_absolute() or ".." in path.parts or str(path) in pins:
            raise ValueError(f"Expected a unique path within the evidence workspace: {path}")
        pins[str(path)] = item["sha256"]
    with verified_sources(args.evidence, pins) as root:
        paths = {name: root / item["path"] for name, item in files.items()}
        emit(run(paths, args.mode, args.work), output_columns(paths, args.mode))


if __name__ == "__main__":
    main()
