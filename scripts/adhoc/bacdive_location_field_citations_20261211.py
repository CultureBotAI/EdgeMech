"""Offline September location_of source-field citation lookup, 2026-12-11.

Match historical category cells to one selected release occurrence or the full eligible family.
Output only ordinal/record/field identities, source-reference identifiers and role metadata.
"""
import argparse
import ast
import csv
import hashlib
import io
import json
import logging
import re
import sqlite3
import subprocess
import tempfile
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import ModuleType

from bacdive_direct_field_population_20261211 import encode, load_catalogue, packed, protected
from bacdive_private_report_20261210 import publish
from bacdive_same_item_pmids_20261209 import items, pmid_fields
from kg_microbe_curation.identity import occurrence_id
from lookup_release_bacdive_citations_20261209 import CATALOG, MEMBER, RELEASE, SCOPE
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries
from verify_bacdive_doi_catalog_20261209 import reference_id
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

PILOT = 2773155
PILOT_SHA = "ec352dea8d6f80c8c403ad619182d3a4185d7f48140a4af106d9f335e5a781c5"
PILOT_ROW = "308d123627a4b68720eeb46490276cff94c7908f4768c1c658b73c0769b07d12"
AUDIT_PILOT = 7182799
AUDIT_PILOT_SHA = "a8acb1414f8708dd1b14c2bc1345cd9e0bc1d183453e61127edf98eef602fc22"
AUDIT_PILOT_ROW = "8123b9fbe6c2b9b4ac527dda1c8297439c6dda4f06a77de72df6cc7b89d22262"
FINALIZATION = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"
GO_AUDIT = "f6527af7779293dbcf71eac6edd111f2e6f53ebaf0b0be403676d6a7850efc84"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
CODE = "a29ccaf97fad660b51299d53a11b76e0f867ee9b91b8a7cdf5f45c616e7aaa4e"
REVISION = "1408e7099d039026d7611c240938d8e177753406"
LOADER = "18ad93c7c658bbec5d23af28ca724c36a5b02c10fcebc3b6e40fdfc19ab4816f"
TABLE = "2dea3d1bb20c72a04b6f64a67e2bb2bdc4f3649b809c5935390239be2791ef1f"
CONSTANTS = "c1c5fd66d8cdb1d897fc2e4a5eed7684c4fda13c90ce3041decde473faa59153"
CHAIN = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
BEFORE = "1e35652ef8b9ebb036582b61e063677571a5eeaddb65fe65920b325732cd34c8"
SECTION = "Isolation, sampling and environmental information"
GROUP = "isolation source categories"
EDGE = "biolink:location_of"


@dataclass(frozen=True)
class CategoryFamily:
    predicate: str
    strain_column: str
    category_column: str
    population: int
    pilot_pins: tuple
    override: str | None = None


LOCATION = CategoryFamily(EDGE, "object", "subject", 222880, ((PILOT, PILOT_ROW), (AUDIT_PILOT, AUDIT_PILOT_ROW)))


def committed(kg, path, sha):
    content = subprocess.check_output(["git", "-C", str(kg), "show", REVISION + ":" + path])
    require(digest(content) == sha, "Historical producer resource differs")
    return content


def category_target(trusted, label, prefix, override):
    if trusted is None:
        return prefix + label.lower() if override is None else None
    return trusted[0] if trusted[3] == override else None


def historical_rules(root, kg, family=LOCATION):
    proof = json.loads(checked_file(root / "historical-bacdive-build-input/whole-file.json", CHAIN))
    historical = kg / "data/issue1224-quarantine-20260929.xjuS9H/production-rebuild/attempt-5cenu5jq/code-before.json"
    snapshot = json.loads(checked_file(historical, BEFORE))
    source_path = "kg_microbe/transform_utils/bacdive/bacdive.py"
    loader_path = "kg_microbe/utils/isolation_source_mapping_utils.py"
    table_path = "mappings/isolation_source_to_ontology.tsv"
    constants_path = "kg_microbe/transform_utils/constants.py"
    for path, sha in ((source_path, CODE), (loader_path, LOADER), (constants_path, CONSTANTS), (table_path, TABLE)):
        require(snapshot[path]["sha256"] == sha, "Historical dependency differs from protected snapshot")
    require(proof["git_revision"] == REVISION and proof["raw_file"]["sha256"] == RAW_SHA
            and proof["runtime_module_sha256"]["kg_microbe.transform_utils.bacdive.bacdive"] == CODE
            and proof["admitted_bacdive_members"]["edges.tsv"]["sha256"] == PRODUCER
            and proof["admitted_bacdive_members"]["source_finalization.json"]["sha256"] == FINALIZATION,
            "Source chain differs")
    committed(kg, source_path, CODE)
    constants = {}
    for node in ast.parse(committed(kg, constants_path, CONSTANTS)).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("TRANSLATION_TABLE_FOR_IDS", "ISOLATION_SOURCE_PREFIX"):
                constants[name] = ast.literal_eval(node.value)
    # Run only this independently hash-pinned, standard-library-only historical loader.
    mod = ModuleType("edgemech_historical_isolation_mapping")
    mod.__file__ = str(kg / loader_path)
    exec(compile(committed(kg, loader_path, LOADER), loader_path, "exec"), mod.__dict__)  # noqa: S102
    mod.logger = logging.Logger("historical_mapping_private")
    mod.logger.addHandler(logging.NullHandler())
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "mappings.tsv"
        path.write_bytes(committed(kg, table_path, TABLE))
        mapping = mod.load_isolation_source_mappings(path)
    translation = str.maketrans(constants["TRANSLATION_TABLE_FOR_IDS"])
    prefix = constants["ISOLATION_SOURCE_PREFIX"]

    def endpoint(raw):
        label = raw.strip().translate(translation)
        trusted = mapping.get(mod.normalize_isolation_source_label(label))
        return category_target(trusted, label, prefix, family.override)

    return endpoint


def release_rows(root, kg, ordinal, family=LOCATION):
    scope_dir = root / "selected-review-scope-v1"
    scope = json.loads(checked_file(scope_dir / "selected-scope-manifest.json", SCOPE))
    require(scope["edge_member_sha256"] == MEMBER and scope["release_manifest_sha256"] == RELEASE, "Scope drift")

    @lru_cache(maxsize=1)
    def bitmap(index):
        part = scope["partitions"][index]
        bits = zlib.decompress(checked_file(scope_dir / part["file"], part["sha256"]))
        require(digest(bits) == part["bitmap_sha256"], "Wrong eligibility bitmap")
        return part["first"], bits

    rows = {}
    hashes = hashlib.sha256()
    file_name = "merged-kg_edges.tsv"
    marker = ("\t" + family.predicate + "\t").encode()
    with (kg / "data/merged/20260929" / file_name).open("rb") as file:
        header = file.readline()
        hashes.update(header)
        columns = header.decode().rstrip().split("\t")
        for n, line in enumerate(file, 1):
            hashes.update(line)
            if (ordinal and n != ordinal) or marker not in line:
                continue
            data = physical(columns, line)
            if data.get("predicate") != family.predicate or data.get("primary_knowledge_source") != "infores:bacdive":
                continue
            first, bits = bitmap((n - 1) // 20000)
            off = n - first
            require(0 <= off < len(bits) * 8, "Wrong scope partition")
            if not bits[off // 8] & (1 << (off % 8)):
                continue
            raw_hash = digest(line)
            uid = occurrence_id(manifest_sha256=RELEASE, member=file_name, member_sha256=MEMBER,
                                row_number=n, row_sha256=raw_hash)
            obj = re.fullmatch(r"kgmicrobe\.strain:bacdive_([1-9][0-9]*)", data[family.strain_column])
            require(obj is not None, "Unrecognized organism endpoint")
            if family.override:
                require(data.get("relation") == family.override and re.fullmatch(r"PATO:[0-9]+", data[family.category_column]),
                        "Unexpected quality edge shape")
            rows[n] = dict(ordinal=n, occurrence_id=uid, row_sha256=raw_hash, bacdive_id=int(obj[1]),
                           key=tuple(sorted(data.items())), **{family.category_column: data[family.category_column]})
    require(hashes.hexdigest() == MEMBER and len(rows) == (1 if ordinal else family.population),
            "Incorrect release enrollment")
    for n, pin in family.pilot_pins:
        if ordinal is None or ordinal == n:
            require(rows[n]["row_sha256"] == pin, "Incorrect pilot row")
    return rows


def physical(header, line):
    values = line.decode().removesuffix("\n").removesuffix("\r").split("\t")
    return {k: v for k, v in zip(header, values, strict=True) if v}


def matched_audit(audit, original, released):
    """Check the old row, the released row and its own embedded replacement evidence."""
    if (audit["source_file"], audit["record_kind"], audit["disposition"]) != ("edges.tsv", "edge", "exact_replacement"):
        return False
    if original.get("subject") != audit["original_id"] or released.get("subject") != audit["canonical_id"]:
        return False
    rebuilt = {k: v for k, v in original.items() if v}
    rebuilt["subject"] = audit["canonical_id"]
    rebuilt["original_subject"] = audit["original_id"]
    if rebuilt != {k: v for k, v in released.items() if k != "go_reference_context"}:
        return False
    witness = json.loads(released["go_reference_context"])
    expected = {k: audit[k] for k in ("original_id", "canonical_id", "authority", "authority_sha256")}
    expected.update(column="subject", replacement_chain=json.loads(audit["replacement_chain"]))
    return witness == [expected]


def restore_original_subjects(kg, rows):
    changed = {n: dict(r["key"]) for n, r in rows.items() if "go_reference_context" in dict(r["key"])}
    if not changed:
        return
    folder = kg / "data/transformed/bacdive"
    final = json.loads(checked_file(folder / "source_finalization.json", FINALIZATION))
    require(final["audit_members"]["go_reference_resolution.tsv"]["sha256"] == GO_AUDIT, "Wrong finalizer audit")
    source = checked_file(folder / "go_reference_resolution.tsv", GO_AUDIT)
    lines = source.splitlines(keepends=True)
    used = set()
    for i, audit in enumerate(csv.DictReader(io.StringIO(source.decode()), delimiter="\t"), 1):
        if audit["record_kind"] != "edge" or audit["source_file"] != "edges.tsv":
            continue
        original = json.loads(audit["original_record_json"])
        for n, released in changed.items():
            if matched_audit(audit, original, released):
                require(n not in used, "More than one exact audit member")
                used.add(n)
                rows[n]["subject"] = audit["original_id"]
                rows[n]["finalizer_audit"] = dict(member_sha256=GO_AUDIT, data_ordinal=i, row_sha256=digest(lines[i]),
                                                  disposition=audit["disposition"])
    require(used == set(changed), "Finalized subject lacks a unique matching audit member")


def producer_rows(kg, rows, family=LOCATION):
    selected = {r["key"] for r in rows.values()}
    matched = defaultdict(list)
    h = hashlib.sha256()
    marker = ("\t" + family.predicate + "\t").encode()
    with (kg / "data/transformed/bacdive/edges.tsv").open("rb") as file:
        header = file.readline()
        h.update(header)
        columns = header.decode().rstrip().split("\t")
        for n, line in enumerate(file, 1):
            h.update(line)
            if marker in line:
                key = tuple(sorted(physical(columns, line).items()))
                if key in selected:
                    matched[key].append([n, digest(line)])
    require(h.hexdigest() == PRODUCER, "Incorrect producer file")
    return matched


def reference_bindings(parent, by_id):
    values = parent.get("@ref", [])
    if not isinstance(values, list):
        values = [values]
    result = []
    for raw in values:
        key = reference_id(raw)
        choices = sorted(by_id.get(key, [])) if key is not None else []
        result.append(dict(reference_id=key, candidate_items=choices))
    return result


def record_projection(r, index, wanted, endpoint, db):
    by_id = defaultdict(list)
    entries = defaultdict(lambda: dict(dois=[], pmids=[]))
    for role, ptr, obj, _ in items(r, index):
        key = reference_id(obj.get("@id"))
        if role == "reference_doi" and key is not None:
            by_id[key].append(ptr)
        pmids, invalid = pmid_fields(obj, ptr)
        require(not invalid, "Unsupported PMID field form")
        for value, field in pmids.items():
            raw_key = field.rsplit("/", 1)[1]
            entries[ptr]["pmids"].append(dict(pointer=field, raw=obj[raw_key], normalized=value))
            entries[ptr]["role"] = role
    for ptr, role, raw, normalized, reference in db.execute(
        "SELECT pointer,role,raw_token,normalized_doi,reference_pointer FROM doi_occurrences "
        "WHERE record_index=? AND role IN ('reference_doi','bibliography_doi','record_doi') ORDER BY rowid", (index,)
    ):
        owner = reference if role == "reference_doi" else ptr.rsplit("/", 1)[0]
        entries[owner]["role"] = role
        entries[owner]["dois"].append(dict(pointer=ptr, raw=raw, normalized=normalized))
    base = f"/{index}/{SECTION}"
    section = r.get(SECTION, {})
    found = defaultdict(list)
    for owner, category in nested_entries(section, GROUP, base):
        bindings = reference_bindings(category, by_id)
        for field, value in category.items():
            if not isinstance(value, str):
                continue
            target = endpoint(value)
            if target not in wanted:
                continue
            # Never emit labels, mapped endpoint terms, coordinates or arbitrary source keys.
            require(re.fullmatch(r"Cat[0-9]+", field) is not None, "Unclassified matching raw category key")
            found[target].append(dict(field_pointer=owner + "/" + field, parent_pointer=owner,
                                      reference_bindings=bindings))
    desc = []
    for ptr, parent in nested_entries(section, "isolation", base):
        refs = reference_bindings(parent, by_id)
        if refs:
            desc.append(dict(parent_pointer=ptr, reference_bindings=refs))
    proj = dict(record_index=index, citation_items=dict(entries), sibling_isolation_references=desc)
    return found, proj


def gather(root, kg, rows, endpoint, category_column="subject"):
    needed = defaultdict(set)
    for r in rows.values():
        needed[r["bacdive_id"]].add(r[category_column])
    owner_indices = defaultdict(list)
    candidates = defaultdict(list)
    contexts = {}
    with sqlite3.connect(":memory:") as db:
        load_catalogue(root, db)
        for idx, r in iter_records(kg / "data/raw/bacdive_strains.json"):
            bid = r["General"]["BacDive-ID"]
            if bid not in needed:
                continue
            owner_indices[bid].append(idx)
            found, contexts[idx] = record_projection(r, idx, needed[bid], endpoint, db)
            for subject, fields in found.items():
                candidates[bid, subject].extend(fields)
        for bid in needed:
            expected = [x[0] for x in db.execute("SELECT record_index FROM records WHERE bacdive_id=? "
                                                 "ORDER BY record_index", (bid,))]
            require(owner_indices[bid] == expected, "Catalogue and raw record identity differ")
    return owner_indices, candidates, contexts


def qualify(fields, indices, producer, contexts):
    parents = sorted({f["parent_pointer"] for f in fields})
    bindings = [b for f in fields for b in f["reference_bindings"]]
    unique_route = len(indices) == len(producer) == len(parents) == 1
    direct = set()
    pmids = set()
    if unique_route:
        items_by_ptr = contexts[indices[0]]["citation_items"]
        for b in bindings:
            if len(b["candidate_items"]) == 1:
                item = items_by_ptr.get(b["candidate_items"][0], {})
                direct.update(d["normalized"] for d in item.get("dois", []))
                pmids.update(p["normalized"] for p in item.get("pmids", []))
    return dict(parent_count=len(parents), candidate_cell_count=len(fields),
                has_unresolved_reference=any(len(b["candidate_items"]) != 1 for b in bindings),
                qualified_field_dois=sorted(direct), qualified_field_pmids=sorted(pmids))


def count_related_identifiers(rows, contexts):
    """Count uniquely resolved sibling references and independent record-level roles."""
    uses = Counter(i for row in rows for i in row["record_indices"])
    supports = defaultdict(Counter)
    for i, context in contexts.items():
        items_by_ptr = context["citation_items"]
        sibling = {b["candidate_items"][0] for parent in context["sibling_isolation_references"]
                   for b in parent["reference_bindings"] if len(b["candidate_items"]) == 1}
        roles = defaultdict(set)
        for ptr, item in items_by_ptr.items():
            for kind in ("dois", "pmids"):
                identifiers = {d["normalized"] for d in item[kind]}
                roles[item["role"], kind].update(identifiers)
                if ptr in sibling:
                    roles["resolved_descriptive_sibling", kind].update(identifiers)
        for group, values in roles.items():
            if values:
                supports[group]["records"] += 1
                supports[group]["originals"] += uses[i]
    return {role + "/" + kind: dict(counts) for (role, kind), counts in sorted(supports.items())}


def run(root, kg, ordinal, family=LOCATION):
    endpoint = historical_rules(root, kg, family)
    rows = release_rows(root, kg, ordinal, family)
    producer = producer_rows(kg, rows, family)
    if family == LOCATION:
        restore_original_subjects(kg, rows)
    indices, candidates, contexts = gather(root, kg, rows, endpoint, family.category_column)
    summary = Counter()
    for r in rows.values():
        bid = r["bacdive_id"]
        sources = producer[r.pop("key")]
        fields = candidates[bid, r.pop(family.category_column)]
        r.update(record_indices=indices[bid], producer_ordinals_and_sha256=sources, matching_raw_cells=fields)
        r.update(qualify(fields, indices[bid], sources, contexts))
        summary["eligible"] += 1
        summary["with_qualified_field_doi"] += bool(r["qualified_field_dois"])
        summary["with_qualified_field_pmid"] += bool(r["qualified_field_pmids"])
        summary["with_immediate_reference"] += any(f["reference_bindings"] for f in fields)
        summary["with_separate_referenced_isolation_sibling"] += any(
            contexts[i]["sibling_isolation_references"] for i in indices[bid])
        roles = {v["role"] for i in indices[bid] for v in contexts[i]["citation_items"].values() if v["dois"]}
        for role in ("reference_doi", "bibliography_doi", "record_doi"):
            summary["record_with_" + role] += role in roles
        for name, count in (("producer_rows", len(sources)), ("raw_records", len(indices[bid])),
                            ("category_cells", len(fields)), ("category_parents", r["parent_count"])):
            summary[name + "_" + ("zero" if not count else "one" if count == 1 else "multiple")] += 1
    return dict(inputs=dict(release=MEMBER, producer=PRODUCER, raw=RAW_SHA, scope=SCOPE, catalogue=CATALOG,
                            producer_code=CODE, loader=LOADER, mapping=TABLE, constants=CONSTANTS, protected_inputs=CHAIN),
                rows=list(rows.values()), records=contexts, counts=dict(summary), scientific_review_credit=0)


def encoded(value):
    return packed(encode(value), 6)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--full", action="store_true")
    p.add_argument("--audit-pilot", action="store_true")
    a = p.parse_args()
    pilot = a.out / "pilot.json.gz"
    audit_path = a.out / "audit-pilot.json.gz"
    if a.audit_pilot:
        require(not a.full, "Choose one pilot or the full population")
        publish(audit_path, encoded(run(a.root, a.kg, AUDIT_PILOT)), allow_identical=True)
        return
    stored = protected(pilot) if a.full else None
    if a.full:
        require(digest(stored) == PILOT_SHA, "Wrong saved pilot before population access")
        audit_saved = protected(audit_path)
        require(digest(audit_saved) == AUDIT_PILOT_SHA, "Wrong saved audit pilot before population access")
    one = run(a.root, a.kg, PILOT)
    control = encoded(one)
    if not a.full:
        publish(pilot, control, allow_identical=True)
        return
    require(stored == control, "Saved single-original lookup differs")
    audit = run(a.root, a.kg, AUDIT_PILOT)
    require(encoded(audit) == audit_saved, "Saved finalizer pilot differs")
    full = run(a.root, a.kg, None)
    require([r for r in full["rows"] if r["ordinal"] == PILOT] == one["rows"]
            and all(full["records"][k] == v for k, v in one["records"].items()), "Pilot changed after expansion")
    require([r for r in full["rows"] if r["ordinal"] == AUDIT_PILOT] == audit["rows"]
            and all(full["records"][k] == v for k, v in audit["records"].items()), "Finalizer pilot changed")
    full["related_identifier_counts"] = count_related_identifiers(full["rows"], full["records"])
    full["inputs"].update(finalizer=FINALIZATION, finalizer_audit=GO_AUDIT)
    product = encoded(full)
    publish(a.out / "full.json.gz", product, allow_identical=True)
    publish(a.out / "summary.json", encode(dict(full["counts"], inputs=full["inputs"], pilot_sha256=digest(control),
                                                 audit_pilot_sha256=digest(audit_saved),
                                                 related_identifier_counts=full["related_identifier_counts"],
                                                 full_sha256=digest(product))), allow_identical=True)


if __name__ == "__main__":
    main()
