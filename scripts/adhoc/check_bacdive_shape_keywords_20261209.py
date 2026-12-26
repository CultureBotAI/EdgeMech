"""Inspect the eleven held cell-shape rows from EdgeMech #345, 2026-12-09.

Reopen original edge rows and inspect only their raw cell-shape fields and
structured shape keywords. Write private occurrence locators and an aggregate.
The base-code comparison uses the same Python version as the release manifest.
"""
import argparse
import ast
import csv
import hashlib
import io
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = "1408e7099d039026d7611c240938d8e177753406"
PACKAGE = "kg_microbe/transform_utils/bacdive"
INDEX = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
INDEX_SUMMARY = "b9178a0aab0164714b4b8a007f2218189bd42fff693e9cffbb402162f6fb07e7"
PILOT = 3095122
HELD = "no_exact_matching_shape_field"


def require(value, message):
    if not value:
        raise ValueError(message)


def source(kg, name):
    return subprocess.check_output(["git", "-C", kg, "show", f"{BASE}:{name}"])


def base_code(kg):
    # Mirror _behaviour_tree_digest from the recorded base, including filename
    # order and the AST serialization used by the release's Python 3.10.11.
    require(sys.version_info[:3] == (3, 10, 11), "Historical code fingerprint requires Python 3.10.11")
    names = subprocess.check_output(
        ["git", "-C", kg, "ls-tree", "-r", "--name-only", BASE, PACKAGE]).decode().splitlines()
    tree = hashlib.sha256()
    for filename in sorted(name for name in names if name.endswith(".py")):
        data = source(kg, filename)
        parsed = ast.dump(ast.parse(data.decode())).encode()
        tree.update(filename.encode() + b"\0" + hashlib.sha256(parsed).digest() + b"\0")
    return tree.hexdigest()


def edge_rows(path, expected_sha, ordinals):
    checksum = hashlib.sha256()
    rows = {}
    with path.open("rb") as handle:
        header = handle.readline()
        checksum.update(header)
        keys = header.rstrip(b"\r\n").split(b"\t")
        for number, line in enumerate(handle, 1):
            checksum.update(line)
            if number in ordinals:
                rows[number] = hashlib.sha256(line).hexdigest(), dict(zip(
                    keys, line.rstrip(b"\r\n").split(b"\t"), strict=True))
    require(checksum.hexdigest() == expected_sha and set(rows) == ordinals, "Original edge rows changed")
    return keys, rows


def licensed_aliases(kg, sheet_bytes, aliases):
    # The raw structured tag must be an unambiguous bare BacDive synonym,
    # including terms outside the morphology branch and historical overrides.
    targets = defaultdict(set)
    for row in csv.DictReader(io.StringIO(sheet_bytes.decode()), delimiter="\t"):
        for word in row["bacdive keyword synonym"].split("|"):
            if word.strip() in aliases:
                targets[word.strip()].add(row["ID"])
    overrides = source(kg, "mappings/canonical/metpo_alias_mappings.tsv")
    for row in csv.DictReader(io.StringIO(overrides.decode()), delimiter="\t"):
        for column in ("subject_label_normalized", "subject_label"):
            word = row[column].strip()
            if word in aliases:
                targets[word].add(row["object_id"])
    return {word: curie for word, curie in aliases.items() if targets[word] == {curie}}


def registered_keyword_path(kg, sheet_bytes):
    routing = source(kg, "mappings/bacdive_phenotype_routing.tsv")
    parents = {row["metpo_parent_id"] for row in csv.DictReader(io.StringIO(routing.decode()), delimiter="\t")
               if row["bacdive_field"] == "cell_shape"}
    advertised = {row["ID"] for row in csv.DictReader(io.StringIO(sheet_bytes.decode()), delimiter="\t")
                  if "General.keywords" in {t.strip() for t in row["bacdive keyword synonym"].split("|")}}
    require(parents == {"METPO:1000666"}, "Unexpected base cell shape parent")
    return hashlib.sha256(routing).hexdigest(), bool(parents & advertised)


def keyword_counts(cases):
    return {
        "distinct_raw_records": len({c["raw_record_index"] for c in cases}),
        "matching_tags_per_occurrence": dict(Counter(str(len(c["exact_shape_keywords"])) for c in cases)),
    }


def keyword_observation(raw, index, selected, field_aliases, keyword_aliases):
    from bacdive_shape_references_20261209 import _fields
    general = raw["General"]
    require(type(general["BacDive-ID"]) is int and general["BacDive-ID"] == selected["bacdive_id"],
            "Raw strain identity differs")
    target = selected["object"]
    shape_fields = [(pointer, value) for pointer, value, _, _ in _fields(raw, index)]
    require(not any(field_aliases.get(value.strip()) == target for _, value in shape_fields),
            "Reported missing shape field actually matches the released object")
    tags = general.get("keywords")
    matches = []
    if isinstance(tags, list):
        for j, tag in enumerate(tags):
            if isinstance(tag, str) and keyword_aliases.get(tag) == target:
                matches.append({"pointer": f"/{index}/General/keywords/{j}", "raw_keyword": tag})
    return {"raw_record_index": index, "cell_shape_string_fields_present": len(shape_fields),
            "keyword_container": "list" if isinstance(tags, list) else "missing_or_nonlist",
            "exact_shape_keywords": matches, "field_linked_doi_credit": 0}


def audit(args):
    from kg_microbe_curation.identity import occurrence_id
    from link_bacdive_cell_shape_citations_20261209 import (
        FINALIZER,
        FINGERPRINT,
        RAW_SHA,
        RELEASE,
        SHEET,
        checked,
        digest,
        encoded,
        iter_records,
        save_once,
        shape_terms,
    )
    path = args.kg
    index = checked(args.index / "occurrences.jsonl", INDEX)
    report = json.loads(checked(args.index / "summary.json", INDEX_SUMMARY))
    require(report["occurrence_jsonl_sha256"] == INDEX and report["dispositions"][HELD] == 11,
            "Wrong field-index population")
    held = [json.loads(line) for line in index.splitlines() if b'"disposition":"no_exact_matching_shape_field"' in line]
    require(len(held) == len({row["row_number"] for row in held}) == 11, "Held population differs")
    selected = [r for r in held if args.phase == "eleven" or r["row_number"] == PILOT]
    require(selected, "Missing pilot")
    release_dir = path / "data/merged/20260929"
    producer_dir = path / "data/transformed/bacdive"
    release = json.loads(checked(release_dir / "manifest.json", RELEASE))
    final = json.loads(checked(producer_dir / "source_finalization.json", FINALIZER))
    fp = json.loads(checked(producer_dir / "source_fingerprint.json", FINGERPRINT))
    for component in release["provenance"]["configured_source_markers"]["bacdive"].split():
        name, short = component.split("=")
        require((fp["schema"]["digest"] if name == "schema" else fp[name]).startswith(short),
                "Producer marker mismatch")
    require(release["provenance"]["commit"] == BASE[:9] + "-dirty" and
            release["provenance"]["python"] == "3.10.11" and
            final["producer_code"]["fingerprint"] == fp["code"], "Historical producer context differs")
    code = subprocess.check_output([args.fingerprint_python, __file__, "code", str(path)], text=True).strip()
    require(code == fp["code"], "Git base cannot attest the finalized producer's package behavior")
    sheet = checked(path / "data/raw/metpo_sheet.tsv", SHEET)
    routing_sha, shape_advertised = registered_keyword_path(path, sheet)
    _, aliases = shape_terms(path, path, final)
    keyword_aliases = licensed_aliases(path, sheet, aliases)
    keys, prows = edge_rows(producer_dir / "edges.tsv", final["members"]["edges.tsv"]["sha256"],
                           {r["producer_rows"][0]["row_number"] for r in selected})
    member = "merged-kg_edges.tsv"
    member_sha = release["members"][member]["sha256"]
    _, rrows = edge_rows(release_dir / member, member_sha, {r["row_number"] for r in selected})
    by_index = defaultdict(list)
    cases = []
    for r in selected:
        require(r["disposition"] == HELD and not r["matching_field_observations"]
                and len(r["producer_rows"]) == len(r["raw_record_indices"]) == 1, "Ambiguous held input")
        n = r["row_number"]
        p = r["producer_rows"][0]
        rsha, rf = rrows[n]
        psha, pf = prows[p["row_number"]]
        require(rsha == r["row_sha256"] and psha == p["sha256"] and pf == {k: rf[k] for k in keys}
                and digest(b"\t".join(pf[k] for k in keys)) == r["producer_projection_sha256"]
                and rf[b"subject"] == f'kgmicrobe.strain:bacdive_{r["bacdive_id"]}'.encode()
                and rf[b"object"] == r["object"].encode() and rf[b"relation"] == b"RO:0002200"
                and rf[b"predicate"] == b"biolink:has_phenotype" and rf[b"primary_knowledge_source"] == b"infores:bacdive",
                "Producer and released assertion differ")
        require(occurrence_id(manifest_sha256=RELEASE, member=member, member_sha256=member_sha,
                              row_number=n, row_sha256=rsha) == r["occurrence_id"], "Occurrence identity differs")
        by_index[r["raw_record_indices"][0]].append((r, {"row_number": n, "occurrence_id": r["occurrence_id"],
                "release_row_sha256": rsha, "producer_row": p["row_number"], "producer_row_sha256": psha}))
    for idx, record in iter_records(path / "data/raw/bacdive_strains.json"):
        for baseline, case in by_index.get(idx, []):
            case.update(keyword_observation(record, idx, baseline, aliases, keyword_aliases))
            cases.append(case)
    require(len(cases) == len(selected), "Incomplete raw record reconstruction")
    cases.sort(key=lambda c: c["row_number"])
    data = b"".join((json.dumps(c, sort_keys=True, separators=(",", ":")) + "\n").encode() for c in cases)
    counts = Counter("matching_keyword" if c["exact_shape_keywords"] else "no_matching_keyword" for c in cases)
    fields = Counter("present" if c["cell_shape_string_fields_present"] else "absent" for c in cases)
    result = {
        "phase": args.phase, "eligible_held_occurrences": len(cases), "keyword_dispositions": dict(counts),
        "cell_shape_field_presence": dict(fields), "raw_sha256": RAW_SHA, "release_manifest_sha256": RELEASE,
        "field_index_sha256": INDEX, "field_index_summary_sha256": INDEX_SUMMARY,
        "producer_finalization_sha256": FINALIZER, "producer_fingerprint_sha256": FINGERPRINT,
        "release_member_sha256": member_sha, "producer_edges_sha256": final["members"]["edges.tsv"]["sha256"],
        "retained_metpo_sheet_sha256": SHEET, "git_base": BASE, "git_base_package_behavior_sha256": code,
        "base_routing_table_sha256": routing_sha, "base_cell_shape_parent_has_general_keywords": shape_advertised,
        "base_alias_mapping_sha256": digest(source(path, "mappings/canonical/metpo_alias_mappings.tsv")),
        "historical_mapping_bytes_verified": False, **keyword_counts(cases),
        "recorded_package_behavior_sha256": fp["code"], "package_behavior_matches": code == fp["code"],
        "keyword_specific_reference_proved": False, "generating_raw_version_certified": False,
        "unique_historical_emission_route_proved": False, "scientific_review_credit": 0,
        "private_cases_sha256": digest(data),
    }
    args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name, payload in (("cases.jsonl", data), ("summary.json", encoded(result))):
        save_once(args.output / name, payload)
        checked(args.output / name, digest(payload))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "code":
        print(base_code(Path(sys.argv[2])))
    else:
        cli = argparse.ArgumentParser(description=__doc__)
        for option in ("kg", "index", "output", "fingerprint-python"):
            cli.add_argument("--" + option, required=True, type=Path)
        cli.add_argument("--phase", required=True, choices=("canary", "eleven"))
        audit(cli.parse_args())
