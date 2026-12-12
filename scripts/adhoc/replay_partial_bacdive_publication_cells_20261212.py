"""Reopen the 4,308 partially matched BacDive publications cells for #321, 2026-12-12.

Read pinned local release, producer, raw and candidate inputs. Write a private JSON
report of numbered source pointers, publication cells and physical producer lines.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from bacdive_activity_field_citations_20261211 import PINS
from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_location_field_citations_20261211 import committed, physical
from bacdive_private_report_20261210 import publish
from bacdive_signed_utilization_sources_20261211 import RELATION, entry_selectors, field_sources
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE
from verify_bacdive_citation_sidecars_20261208 import iter_records
from verify_bacdive_doi_catalog_20261209 import reference_id
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = 3207421
PILOT_SHA = "a36542e8a80c4ce1c227deab6fab76becc34937b05884f77a36803f354d778fb"
INDEX = "92bd65c0045c8824f324f7c38e8ba99413f214fafb622927aecb6236a9733030"
PARTIAL = "276460337a5ddd1275cd21f4a4a6e36881b556bcd601c863295faf3b1d2966da"
MODULES = {
    "kg_microbe/transform_utils/bacdive/bacdive.py": PINS["transform"],
    "kg_microbe/transform_utils/bacdive/references.py": "6c27967a0587643faa460c161e12dfdff8616d480a6b27fa28c703b14e1617b9",
    "kg_microbe/transform_utils/bacdive/emission.py": "9348d5d00f6f05c2b0f46c9979f4a269e6485f2baf19380d420278e73dec4cf5",
    "kg_microbe/utils/provenance.py": "d2b4c90776e653bca956d282f6c6cbe1b8a3717ba1b7110b67f29c37df766995",
}


def inputs(root, phase):
    with closing(sqlite3.connect(":memory:")) as conn:
        conn.deserialize(checked_file(root / "release-field-citation-evidence-20261212/full.sqlite", INDEX))
        conn.row_factory = sqlite3.Row
        sql = "SELECT * FROM originals WHERE map_status='matched_some_alternative_positions'"
        if phase == "pilot":
            sql += " AND ordinal=?"
        rows = {r["ordinal"]: dict(r) for r in conn.execute(sql, (PILOT,) if phase == "pilot" else ())}
    require(len(rows) == (1 if phase == "pilot" else 4308), "Unexpected partial population")
    return rows


def scan(path, pin, accept, consume):
    """Hash the same bytes from which the accepted rows are decoded. Ordinals exclude the header."""
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        require(len(set(columns)) == len(columns), "Duplicate TSV column")
        for n, line in enumerate(stream, 1):
            hasher.update(line)
            if accept(n, line):
                consume(n, line, physical(columns, line))
    require(hasher.hexdigest() == pin, "Physical TSV differs from September input")


def signature(row):
    return frozenset((k, v) for k, v in row.items() if k != "publications")


def get_physical(kg, originals):
    release = {}
    groups = defaultdict(list)

    def add_original(n, line, row):
        saved = originals[n]
        pin = digest(line)
        oid = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                            row_number=n, row_sha256=pin)
        require((pin, oid, row["predicate"]) == (saved["row_sha256"], saved["occurrence_id"], saved["predicate"]),
                f"Different physical original at {n}")
        require(row["relation"] == RELATION and row["primary_knowledge_source"] == "infores:bacdive",
                f"Unexpected producer route at {n}")
        release[n] = row
        groups[signature(row)].append(n)

    scan(kg / "data/merged/20260929/merged-kg_edges.tsv", MEMBER, lambda n, _: n in originals, add_original)
    require(release.keys() == originals.keys(), "Incomplete release scan")
    subjects = {r["subject"].encode() for r in release.values()}
    producers = defaultdict(list)

    def add_producer(n, line, row):
        for ordinal in groups.get(signature(row), ()):
            producers[ordinal].append(dict(file_line=n + 1, sha256=digest(line), cell=row["publications"]))

    scan(kg / "data/transformed/bacdive/edges.tsv", PINS["producer"],
         lambda _, line: line.partition(b"\t")[0] in subjects, add_producer)
    return release, producers


def publication(value):
    """Independent implementation of the pinned writer's whole-field DOI rule."""
    if not isinstance(value, str):
        return None
    key = re.sub(r"^(doi:|https?://(?:dx\.)?doi\.org/)", "", value.strip(), flags=re.I).lower()
    if (re.fullmatch(r"10\.\d{4,9}/[^\s|]+", key, flags=re.ASCII) and not key.startswith("10.13145/bacdive")
            and all(ord(c) >= 32 and ord(c) != 127 for c in key)):
        return "doi:" + key
    return None


def numbered_items(record, index):
    references = record["Reference"]
    refs = defaultdict(list)
    items = enumerate(references) if isinstance(references, list) else [(None, references)]
    for number, item in items:
        suffix = "" if number is None else f"/{number}"
        refs[reference_id(item["@id"])].append((f"/{index}/Reference{suffix}", publication(item.get("doi/url"))))
    return refs


def candidate_cells(record, index, saved, edge, selectors):
    """Enumerate the target's entry positions again, then resolve each actual parent against its record."""
    bid = record["General"]["BacDive-ID"]
    require(edge["subject"] == f"kgmicrobe.strain:bacdive_{bid}", "Different physical strain")
    url = f"https://bacdive.dsmz.de/strain/{bid}"
    refs = numbered_items(record, index)
    matches = field_sources(record, selectors, None)[edge["object"]]
    mapped = json.loads(saved["candidates"])
    require([m[1] for m in matches] == [c["position"] for c in mapped], "Raw candidate enumeration differs")
    rows = []
    for (_, position, parent), candidate in zip(matches, mapped, strict=True):
        binding, = candidate["bindings"]
        actual = parent["@ref"]
        numbers = actual if isinstance(actual, list) else [actual]
        number, = {reference_id(x) for x in numbers}
        require(number is not None and number == binding["reference_id"], "Parent reference differs")
        (pointer, doi), = refs[number]
        require(binding["candidate_items"] == [pointer], "Native numbered item differs")
        cell = "|".join([doi, url]) if doi else url
        rows.append(dict(position=position, reference=number, item=pointer, cell=cell))
    return rows


def compare(n, saved, release, produced, candidates, prior):
    cell = release["publications"]
    doi_tokens = [token for token in cell.split("|") if token.startswith("doi:")]
    require(doi_tokens == ["doi:" + saved["doi"]], f"Released DOI label differs from the physical cell at {n}")
    matches = [r for r in candidates if r["cell"] == cell]
    require((prior["row_sha256"], prior["doi"], prior["candidate_positions"], prior["doi_matched_positions"]) ==
            (saved["row_sha256"], saved["doi"], [r["position"] for r in candidates], [r["position"] for r in matches]),
            f"Complete-cell results disagree with the dated DOI-position index at {n}")
    require(produced and any(r["cell"] == cell for r in produced), f"No complete producer match at {n}")
    native = Counter(r["cell"] for r in candidates)
    observed = Counter(r["cell"] for r in produced)
    return dict(ordinal=n, occurrence_id=saved["occurrence_id"], row_sha256=saved["row_sha256"],
                released_doi=saved["doi"], released_cell=cell, candidates=candidates, producer_rows=produced,
                matching_positions=[r["position"] for r in matches],
                matching_numbered_items=sorted({r["item"] for r in matches}),
                identical_cell_sets=native.keys() == observed.keys(), identical_cell_multiplicities=native == observed)


def replay(root, kg, phase):
    checked_file(root / "historical-bacdive-build-input/whole-file.json", PINS["historical_source"])
    for name, pin in MODULES.items():
        committed(kg, name, pin)
    saved = inputs(root, phase)
    positions = checked_file(root / "partial-field-citation-positions-4308-20261211/partial-positions.jsonl", PARTIAL)
    prior = {r["ordinal"]: r for r in map(json.loads, positions.splitlines()) if r["ordinal"] in saved}
    require(prior.keys() == saved.keys(), "Dated DOI-position cohort differs")
    release, producers = get_physical(kg, saved)
    selectors = {pred: entry_selectors(kg / "data/raw", pred) for pred in {r["predicate"] for r in release.values()}}
    pending = defaultdict(list)
    for n, row in saved.items():
        pending[int(row["record_pointer"].removeprefix("/"))].append(n)
    results = {}
    for index, record in iter_records(kg / "data/raw/bacdive_strains.json"):
        for n in pending.pop(index, ()):
            candidates = candidate_cells(record, index, saved[n], release[n], selectors[saved[n]["predicate"]])
            results[n] = compare(n, saved[n], release[n], producers[n], candidates, prior[n])
    require(not pending and results.keys() == saved.keys(), "Raw record coverage incomplete")
    rows = [results[n] for n in sorted(results)]
    source_pins = {k: PINS[k] for k in ("historical_source", "release_member", "producer", "raw", "property_source")}
    return dict(phase=phase, index_sha256=INDEX, dated_partial_sha256=PARTIAL,
                historical_writer_modules=MODULES, source_pins=source_pins, rows=rows,
                position_counts=dict(Counter(len(r["matching_positions"]) for r in rows)),
                numbered_item_counts=dict(Counter(len(r["matching_numbered_items"]) for r in rows)),
                identical_cell_sets=sum(r["identical_cell_sets"] for r in rows),
                identical_cell_multiplicities=sum(r["identical_cell_multiplicities"] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Private DOI workspace")
    parser.add_argument("kg", type=Path, help="September KG-Microbe checkout and data")
    parser.add_argument("output", type=Path, help="Existing private output directory")
    parser.add_argument("phase", choices=("pilot", "full"))
    args = parser.parse_args()
    pilot = args.output / "pilot.json"
    if args.phase == "full":
        pilot_bytes = protected(pilot)
        require(digest(pilot_bytes) == PILOT_SHA, "Saved control does not match the complete verified pilot")
        prior = json.loads(pilot_bytes)
    report = replay(args.root, args.kg, args.phase)
    control, = [r for r in report["rows"] if r["ordinal"] == PILOT]
    require(len(control["candidates"]) == 4 and len(control["matching_positions"]) == 2
            and control["matching_numbered_items"] == ["/11614/Reference/4"], "Control citation differs")
    if args.phase == "full":
        require(prior["rows"] == [control], "Saved control differs on full replay")
    publish(args.output / (args.phase + ".json"), encode(report), allow_identical=True)
    print(args.phase, len(report["rows"]), report["position_counts"], report["numbered_item_counts"])


if __name__ == "__main__":
    main()
