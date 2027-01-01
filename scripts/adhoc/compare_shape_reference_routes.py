"""Compare retained cell-shape and General keyword owners, EdgeMech 2026-12-14.

Reopen the complete pinned BacDive JSON and cite only exact numbered entries.
The output is private per-ordinal reference evidence and aggregate counts.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_shape_references_20261209 import _fields, _key, _owner_refs, _reference_entries
from compare_shape_physical_doi_pairs import file_sha
from verify_bacdive_citation_sidecars_20261208 import iter_records

INDEX = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
SHEET = "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
TYPED = {"reference_doi", "bibliography_doi"}
BASE = "1408e7099d039026d7611c240938d8e177753406"


def licensed_aliases(kg, sheet, aliases):
    """Keep literal tags that identify just their shape throughout both source vocabularies."""
    targets = defaultdict(set)
    for row in csv.DictReader(io.StringIO(sheet.decode()), delimiter="\t"):
        for name in row["bacdive keyword synonym"].split("|"):
            targets[name.strip()].add(row["ID"])
    blob = BASE + ":mappings/canonical/metpo_alias_mappings.tsv"
    overrides = subprocess.check_output(["git", "-C", kg, "show", blob], text=True)
    for row in csv.DictReader(io.StringIO(overrides), delimiter="\t"):
        for field in ("subject_label_normalized", "subject_label"):
            targets[row[field].strip()].add(row["object_id"])
    return {
        name: identifier for name, identifier in aliases.items() if targets[name] == {identifier}
    }


def normal(value):
    return value.lower().replace(" ", "_").replace("-", "_")


def tags(general, index, target, aliases):
    values = general.get("keywords")
    norm = {normal(k) for k, v in aliases.items() if v == target}
    others = {normal(k) for k, v in aliases.items() if v != target}
    items = enumerate(values) if isinstance(values, list) else [(None, values)]
    root = f"/{index}/General"
    matches = []
    for number, value in items:
        if not isinstance(value, str) or normal(value) not in norm:
            continue
        ptr = root + "/keywords" + ("" if number is None else f"/{number}")
        if number is None:
            kind = "scalar_candidate"
        elif aliases.get(value) == target:
            kind = "literal_list"
        elif normal(value) in others:
            kind = "collision_candidate"
        else:
            kind = "normalized_list_candidate"
        matches.append({"pointer": ptr, "value": value, "kind": kind})
    return matches


def numbered(refs, groups):
    answer = []
    for pointer, native in refs:
        key = _key(native)
        entries = groups.get(key, [])
        if key is None:
            resolution = "invalid"
        elif not entries:
            resolution = "missing"
        elif len(entries) == 1:
            resolution = "unique"
        else:
            resolution = "duplicate"
        answer.append(
            {
                "ref_pointer": pointer,
                "raw_reference_id": native,
                "reference_id": key,
                "resolution": resolution,
                "entries": entries,
            }
        )
    return answer


def key_sets(links):
    """Keep an empty alternative for unbound, invalid or ambiguous references."""
    if not links:
        return [set()]
    return [
        {
            d["normalized_doi"]
            for e in link["entries"]
            for d in e["doi_occurrences"]
            if d["role"] in TYPED
        }
        if link["resolution"] == "unique"
        else set()
        for link in links
    ]


def routes(row, record, index, db, aliases, bare):
    general = record["General"]
    if general["BacDive-ID"] != row["bacdive_id"]:
        raise ValueError("Raw record identity differs")
    observed = {
        (p, val)
        for p, val, _, _ in _fields(record, index)
        if aliases.get(val.strip()) == row["object"]
    }
    fields = row["matching_field_observations"]
    if observed != {(f["field_pointer"], f["raw_shape"]) for f in fields}:
        raise ValueError("Raw cell-shape fields differ from the authenticated census")
    keyword = tags(general, index, row["object"], bare)
    refs = _owner_refs(general, f"/{index}/General") if keyword else []
    groups = _reference_entries(record, index, {_key(v) for _, v in refs} - {None}, db)
    genlinks = numbered(refs, groups)
    exact = any(t["kind"] == "literal_list" for t in keyword)
    route = {
        (True, True): "dual",
        (True, False): "structured_only",
        (False, True): "keyword_only",
        (False, False): "neither_exact",
    }[bool(fields), exact]
    paths = [s for f in fields for s in key_sets(f["reference_links"])]
    if exact:
        paths.extend(key_sets(genlinks))
    union = set().union(*paths)
    common = set.intersection(*paths) if paths else set()
    if not union:
        status = "no_typed_key"
    elif len(union) > 1:
        status = "multiple_typed_keys"
    else:
        status = "common_one" if common else "partial_one"
    return {
        "ordinal": row["row_number"],
        "occurrence_id": row["occurrence_id"],
        "row_sha256": row["row_sha256"],
        "record_index": index,
        "bacdive_id": row["bacdive_id"],
        "object": row["object"],
        "producer_rows": row["producer_rows"],
        "structured_fields": fields,
        "general_tags": keyword,
        "general_numbered_links": genlinks,
        "route": route,
        "literal_status": status,
        "common_literal_keys": sorted(common),
        "any_literal_keys": sorted(union),
    }


def run(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    sheet = (args.kg / "data/raw/metpo_sheet.tsv").read_bytes()
    originals = args.occurrences.read_bytes()
    if (
        hashlib.sha256(originals).hexdigest(),
        file_sha(args.catalog),
        hashlib.sha256(sheet).hexdigest(),
    ) != (
        INDEX,
        CATALOG,
        SHEET,
    ):
        raise ValueError("Historical source identity differs")
    aliases = {}
    for term in csv.DictReader(io.StringIO(sheet.decode()), delimiter="\t"):
        if term["parent classes (one strongly preferred)"] == "cell shape":
            for alias in filter(None, term["bacdive keyword synonym"].split("|")):
                if alias in aliases:
                    raise ValueError("Cell shape alias is ambiguous")
                aliases[alias] = term["ID"]
    bare = licensed_aliases(args.kg, sheet, aliases)
    selected = defaultdict(list)
    for line in originals.splitlines():
        row = json.loads(line)
        if args.ordinal is None or args.ordinal == row["row_number"]:
            [idx] = row["raw_record_indices"]
            selected[idx].append(row)
    if not selected:
        raise ValueError("Ordinal outside shape census")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with (
        tempfile.TemporaryDirectory(dir=args.output.parent) as stage,
        closing(
            sqlite3.connect(args.catalog.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db,
    ):
        staged = Path(stage) / "positions.jsonl"
        with staged.open("w") as handle:
            for index, record in iter_records(args.kg / "data/raw/bacdive_strains.json"):
                for row in selected.pop(index, []):
                    result = routes(row, record, index, db, aliases, bare)
                    handle.write(
                        json.dumps(
                            result, sort_keys=True, ensure_ascii=False, separators=(",", ":")
                        )
                        + "\n"
                    )
                    counts[(result["route"], result["literal_status"])] += 1
        if selected or file_sha(args.catalog) != CATALOG:
            raise ValueError("Source coverage or catalog changed")
        os.link(staged, args.output)
    return [
        {"route": r, "literal_status": s, "originals": n} for (r, s), n in sorted(counts.items())
    ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "catalog", "occurrences", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--ordinal", type=int)
    print(json.dumps(run(p.parse_args()), indent=2))
