"""Reconcile the September MicrobeDecoder literature cohort and historic DOI assignments.

Inputs are the retained cohort, native CSV and producer, September graph, measured
holdings and previous coverage on M1. Output is private bibliographic provenance.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from kg_microbe_curation.identity import occurrence_id
from verify_native_local_assessment_delta_20261210 import publish

SOURCE = "infores:microbedecoder-literature"
COHORT = "bd3d9ad56e74a4661830a9253b4fc58006ac6b6a081b57ba42e6497e7a50681d"
ORIGINALS = "06436e6f4243692805f7b9d40d241316ad27566e33900f1f974fddc4620ced2f"
RESOLUTION = "6cd06e897902c6dd0b260612d10397bfc367c1586d8ce3c879132e09db7b2791"
CSV = "0c6ff730a108720a5d6972400f2bccf2eca8621713b62736abdf5df0fb188c95"
PRODUCER = "5476c0d905ad454e90ff86ec40c175a04d7bbe0c8b1475a23a20cab0b52615f9"
ROSTER = "800c089357544b24c0b72c6dc7838cff0e640653c59f4976aeb4d502e862eb5c"
HOLDINGS = "f0671cdb5853393fd93023cd9d541917d1f2817efbe57f2f35119e2deb77bb73"
CURRENT = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
SOURCE_ID = re.compile(rf"sha256:{CSV}#record=([1-9][0-9]*)")
METHODS = {"europepmc_species_year", "europepmc_title_year", "crossref_bibliographic_verified"}


def read(path, pin):
    return json.loads(core.pinned(path, pin))


def source_id(row):
    match = SOURCE_ID.fullmatch(row["fields"]["source_record"])
    core.require(match is not None, "Missing native CSV record")
    return int(match[1])


def native_rows(path, numbers):
    with zipfile.ZipFile(path) as z:
        core.require(z.namelist().count("database.csv") == 1, "Ambiguous native member")
        raw = z.read("database.csv")
    core.require(core.sha(raw) == CSV, "Native CSV digest differs")
    text = io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", errors="surrogateescape", newline="")
    return {n: row for n, row in enumerate(csv.DictReader(text), 1) if n in numbers}


def producer_rows(path, originals):
    wanted = {r["fields"]["source_record"] for r in originals}
    found = defaultdict(list)
    whole = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        whole.update(header)
        names = header.decode().rstrip("\r\n").split("\t")
        for physical, line in enumerate(stream, 2):
            whole.update(line)
            if b"\tinfores:microbedecoder-literature\t" in line:
                cells = line.decode().rstrip("\r\n").split("\t")
                row = dict(zip(names, cells, strict=True))
                if row["primary_knowledge_source"] == SOURCE and row["source_record"] in wanted:
                    found[tuple(cells)].append((physical, core.sha(line)))
    core.require(whole.hexdigest() == PRODUCER, "Producer digest differs")
    return names, found


def citation_text(data):
    return data.decode("utf-8", errors="replace").replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def check_source(original, names, producer, native):
    graph = original["fields"]
    core.require(graph["primary_knowledge_source"] == SOURCE, "Unexpected source")
    emitted = producer.get(tuple(graph[col] for col in names))
    core.require(emitted, "Producer columns differ from release")
    source = native[source_id(original)]
    raw = source["Literature_Citation"].encode("utf-8", errors="surrogateescape")
    core.require(base64.b64decode(graph["source_citation_base64"], validate=True) == raw and
                 graph["source_citation"] == citation_text(raw), "Literature citation field differs")
    column = graph["source_column"]
    core.require(column.startswith("Literature_") and source.get(column) not in ("", "NA", None),
                 "Missing native literature column")
    return {"native_record": source_id(original), "native_citation_sha256": core.sha(raw),
            "native_value_sha256": core.sha(source[column].encode("utf-8", errors="surrogateescape")),
            "source_column": column, "producer_rows": emitted}


def doi_key(identifier):
    core.require(identifier.startswith("doi:10."), "Unrecognized DOI prefix")
    return identifier[4:].lower()


def assignment_evidence(original, candidates):
    fields = original["fields"]
    if original["references"]:
        keys = []
        for identifier, locations in original["references"].items():
            key = doi_key(identifier)
            core.require(locations and all(
                fields[loc["field"]][loc["start"]:loc["end"]] == loc["raw"] and
                loc["raw"].lower() == key for loc in locations
            ), "Original direct DOI span differs")
            keys.append(key)
        return "literal", sorted(keys), None
    core.require(not fields["publications"], "Unaccounted released publication token")
    resolution = candidates[fields["source_citation"]]
    core.require(resolution["match_method"] in METHODS, "Unregistered original match method")
    return "historical_candidate", [doi_key(resolution["resolved_doi"])], resolution["match_method"]


def resources(key, roster, library):
    if key not in roster:
        core.require(key not in library, "Holdings receipt appears outside its typed-DOI scope")
        return {"in_typed_bacdive_roster": False, "holdings_measured": False, "hosts": {"m1": None, "m5": None}}
    entry = library.get(key, {})
    return {"in_typed_bacdive_roster": True, "holdings_measured": True,
            "hosts": {host: sorted({item["kind"] for item in entry.get(host, [])})
                      for host in ("m1", "m5")}}


def run(args, selection):
    manifest = read(args.cohort / "manifest.json", COHORT)
    originals = read(args.cohort / "occurrences.json", ORIGINALS)
    by_n = {r["row_number"]: r for r in originals}
    core.require(len(by_n) == len(originals) == manifest["selected"] == 463 and
                 manifest["occurrences_sha256"] == ORIGINALS, "Cohort roster changed")
    candidates = read(args.resolution, RESOLUTION)["resolutions"]
    by_text = {r["source_citation"]: r for r in candidates}
    core.require(len(candidates) == len(by_text) == 38, "Ambiguous exact historical citation")
    subset = originals if selection is None else [by_n[selection]]
    if selection is not None:
        core.require(not subset[0]["references"], "Pilot must exercise the historical bibliography route")
    selected = {r["row_number"] for r in subset}
    physical = core.physical_rows(args.release / core.MEMBER, selected, core.MEMBER_SHA, manifest["source"]["source_rows"])
    scope_dir = args.audit / "selected-review-scope-v1"
    scope = read(scope_dir / "selected-scope-manifest.json", core.SCOPE)
    history = core.historical_pairs(args.audit)
    current = {r["ordinal"]: r for r in read(args.audit / "authored-task65-citations-191-20261210/final-724/index-191.json", CURRENT)["rows"]}
    roster = read(args.audit / "roster-field-attribution-20261210/full.json", ROSTER)["doi_mention_counts"]
    library = read(args.audit / "library-bacdive-availability-1700-20261210/bound-full.json", HOLDINGS)["resources"]
    native = native_rows(args.native, {source_id(row) for row in subset})
    names, producer = producer_rows(args.producer, subset)
    rows = []
    seen = Counter()
    for row in subset:
        n = row["row_number"]
        digest = physical[n]
        oid = occurrence_id(manifest_sha256=core.MANIFEST, member=core.MEMBER, member_sha256=core.MEMBER_SHA,
                            row_number=n, row_sha256=digest)
        raw = base64.b64decode(row["source_row_base64"], validate=True)
        original_cells = dict(zip(manifest["source"]["header"], raw.decode().rstrip("\r\n").split("\t"), strict=True))
        core.require((digest, oid) == (row["row_sha256"], row["occurrence_id"]) and core.sha(raw) == digest
                     and original_cells == row["fields"], "Physical release identity or named fields differ")
        core.require(core.eligible(scope_dir, scope, n), "Selected original outside eligible scope")
        core.require(n not in history or history[n] == oid, "Historical occurrence does not match")
        core.require(n not in current or (current[n]["occurrence_id"], current[n]["row_sha256"]) == (oid, digest),
                     "Authored occurrence does not match")
        route, keys, method = assignment_evidence(row, by_text)
        if route == "historical_candidate":
            seen[row["fields"]["source_citation"]] += 1
        rows.append({"ordinal": n, "occurrence_id": oid, "row_sha256": digest,
                     **check_source(row, names, producer, native), "route": route, "method": method,
                     "historical_488": n in history, "authored_191": n in current,
                     "doi_keys": {key: resources(key, roster, library) for key in keys}})
    if selection is None:
        core.require(dict(seen) == {key: row["edge_count"] for key, row in by_text.items()},
                     "Per-citation native occurrence frequencies differ")
    return {"pilot_ordinal": selection, "rows": rows, "summary": summarize(rows), "scientific_credit": 0}


def summarize(rows):
    by_route = defaultdict(set)
    result = {}
    for route in ("literal", "historical_candidate", "union"):
        block = [r for r in rows if route == "union" or r["route"] == route]
        keys = {key: value for r in block for key, value in r["doi_keys"].items()}
        measured = {key: value for key, value in keys.items() if value["holdings_measured"]}
        by_route[route] = set(keys)
        result[route] = {
            "originals": len(block), "doi_keys": len(keys),
            "typed_keys": sum(v["in_typed_bacdive_roster"] for v in keys.values()),
            "typed_originals": sum(any(v["in_typed_bacdive_roster"] for v in r["doi_keys"].values()) for r in block),
            "unmeasured_keys": len(keys) - len(measured),
            "all_doi_keys_measured_originals": sum(r["doi_keys"].keys() <= measured.keys() for r in block),
            "no_doi_keys_measured_originals": sum(r["doi_keys"].keys().isdisjoint(measured) for r in block),
            "historical_488": sum(r["historical_488"] for r in block), "authored_191": sum(r["authored_191"] for r in block),
            "verified_holdings": {}
        }
        for host in ("m1", "m5"):
            for label, kinds in (("any", None), ("body", {"pdf", "fulltext"})):
                held = {k for k, v in measured.items() if (bool(v["hosts"][host]) if kinds is None else bool(kinds.intersection(v["hosts"][host])))}
                result[route]["verified_holdings"][f"{host}_{label}"] = {
                    "keys": len(held), "originals": sum(bool(held.intersection(r["doi_keys"])) for r in block)}
    result["keys_on_both_routes"] = sorted(by_route["literal"] & by_route["historical_candidate"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("cohort", "resolution", "audit", "release", "native", "producer", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one", type=int)
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    if args.pilot:
        saved = json.loads(args.pilot.read_bytes())
        n = saved["pilot_ordinal"]
        core.require(type(n) is int and json.loads(json.dumps(run(args, n))) == saved, "Complete pilot does not reproduce")
    report = run(args, args.one)
    print(publish(args.release.resolve(strict=True), args.out.absolute(), report))


if __name__ == "__main__":
    main()
