"""Trace BacDive's original annotation references for the #775 compilation cohort, 2026-12-10.

Read two frozen local inputs. Save private occurrence, field and reference-item
witnesses, keeping cross-record number matches separate from same-record targets.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from authored_publication_worklist_20261210 import encoded
from bacdive_private_report_20261210 import publish
from bacdive_same_item_pmids_20261209 import items, pmid_fields
from catalog_bacdive_dois_20261209 import doi_literals, pointer, ref_key, references
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

COHORT = "a9b9992539b24a9d65004dc7ea683941ebf3e8cccf6e04f1a0a17dc1533858b5"
COMPILER = "10.1128/msphere.00237-17"
PILOT = 3221149


def doi_keys(value):
    return sorted({token[3] for token in doi_literals(value)}) if isinstance(value, str) else []


def fields_for(record, index, field):
    parts = field.split("/")
    require(parts[:2] == ["", str(index)], "Field pointer is outside its record")
    owner = record
    for part in parts[2:-1]:
        key = part.replace("~1", "/").replace("~0", "~")
        owner = owner[int(key)] if isinstance(owner, list) else owner[key]
    return owner, owner[parts[-1]]


def located_values(parent, name, entry):
    if name not in entry:
        return []
    base = f"{parent}/{name}"
    value = entry[name]
    if isinstance(value, list):
        return [(f"{base}/{n}", item) for n, item in enumerate(value)]
    return [(base, value)]


def compiler_links(index, record, field, refs):
    owner, value = fields_for(record, index, field)
    links = []
    for ref_path, field_id in located_values(field.rsplit("/", 1)[0], "@ref", owner):
        key = ref_key(field_id)
        if key is None:
            continue
        matches = [(path, entry) for path, entry in refs.items() if ref_key(entry.get("@id")) == key]
        for path, entry in matches:
            if COMPILER not in doi_keys(entry.get("doi/url")):
                continue
            parent = pointer(index, path)
            targets = [{"pointer": p, "raw_id": v, "key": ref_key(v)}
                       for p, v in located_values(parent, "ID_cross_reference", entry)]
            links.append({"field_reference": ref_path, "field_id": field_id,
                          "compiler_item": parent, "compiler_item_id": entry["@id"],
                          "compiler_doi_pointer": parent + "/doi~1url",
                          "matching_owner_ids": len(matches), "target_field_present": "ID_cross_reference" in entry,
                          "targets": targets})
    require(links, f"Compiler reference missing at {field}")
    return {"raw_value": value, "compiler_links": links}


def read_owners(raw, cohort):
    requested = defaultdict(set)
    for row in cohort:
        for field in row["field_pointers"]:
            requested[int(field.split("/")[1])].add(field)
    fields = {}
    bibliography = defaultdict(lambda: defaultdict(list))
    for index, record in iter_records(raw):
        if index not in requested:
            continue
        refs = references(record)
        for field in sorted(requested[index]):
            fields[field] = compiler_links(index, record, field, refs)
        for role, path, entry, names in items(record, index):
            if role == "bibliography_doi":
                for name in names:
                    for key in doi_keys(entry.get(name)):
                        bibliography[index][key].append(f"{path}/{name}")
    require(set(fields) == set().union(*requested.values()), "Requested raw fields missing")
    return fields, bibliography


def read_targets(raw, keys):
    by_key = {key: [] for key in sorted(keys)}
    for index, record in iter_records(raw):
        for path, entry in references(record).items():
            key = ref_key(entry.get("@id"))
            if key not in by_key:
                continue
            item = pointer(index, path)
            pmids, invalid = pmid_fields(entry, item)
            by_key[key].append({"record_index": index, "bacdive_id": record["General"]["BacDive-ID"],
                                "item": item, "raw_id": entry["@id"],
                                "doi_keys": doi_keys(entry.get("doi/url")), "pmids": pmids,
                                "invalid_pmid_fields": invalid})
    return by_key


def compare(row, fields, targets, bibliography):
    local, ambiguous_dois, elsewhere, keys = set(), set(), set(), set()
    ambiguous, unsupported = False, False
    corroboration = defaultdict(set)
    for field in row["field_pointers"]:
        index = int(field.split("/")[1])
        for link in fields[field]["compiler_links"]:
            for target in link["targets"]:
                key = target["key"]
                if key is None:
                    unsupported = True
                    continue
                keys.add(key)
                hits = targets[key]
                same = [r for r in hits if r["record_index"] == index]
                if len(same) > 1 or link["matching_owner_ids"] != 1:
                    ambiguous = True
                    ambiguous_dois.update(d for r in same for d in r["doi_keys"])
                else:
                    local.update(d for r in same for d in r["doi_keys"])
                other = {d for r in hits if r["record_index"] != index for d in r["doi_keys"]}
                elsewhere.update(other)
                for d in other:
                    corroboration[d].update(bibliography[index].get(d, ()))
    remote_only = elsewhere - local - ambiguous_dois
    return {**{k: row[k] for k in ("ordinal", "occurrence_id", "row_sha256", "family",
                                   "tier", "article_doi", "field_pointers")},
            "target_ids": sorted(keys), "unsupported_id": unsupported,
            "ambiguous_local_binding": ambiguous, "same_record_dois": sorted(local),
            "ambiguous_same_record_dois": sorted(ambiguous_dois),
            "other_record_only_dois": sorted(remote_only),
            "other_record_only_with_own_bibliography": {
                d: sorted(corroboration[d]) for d in sorted(remote_only) if corroboration[d]}}


def report(cohort, fields, targets, bibliography):
    rows = [compare(r, fields, targets, bibliography) for r in cohort]
    paths = sorted({p for r in rows for p in r["field_pointers"]})
    ids = sorted({key for r in rows for key in r["target_ids"]})
    summary = {}
    for family in ["all", "shape", "gram", "motility"]:
        group = [r for r in rows if family == "all" or r["family"] == family]
        counter = Counter()
        for r in group:
            counter["originals"] += 1
            counter["with_numeric_target"] += bool(r["target_ids"])
            counter["with_any_same_record_doi"] += bool(r["same_record_dois"])
            local = r["same_record_dois"] or r["ambiguous_same_record_dois"]
            counter["with_ambiguous_local_doi"] += bool(r["ambiguous_same_record_dois"])
            counter["with_only_other_record_doi"] += bool(r["other_record_only_dois"]) and not local
            counter["without_doi_at_any_target"] += not (local or r["other_record_only_dois"])
            counter["other_record_candidate_in_own_bibliography"] += bool(r["other_record_only_with_own_bibliography"])
            counter["same_record_doi_matches_strict_article"] += r["tier"] == "strict" and r["article_doi"] in r["same_record_dois"]
            counter["other_record_only_doi_matches_strict_article"] += r["tier"] == "strict" and r["article_doi"] in r["other_record_only_dois"]
        summary[family] = dict(counter)
    return {"cohort_sha256": COHORT, "raw_bacdive_sha256": RAW_SHA,
            "compiler": COMPILER, "summary": summary, "originals": rows,
            "fields": {p: fields[p] for p in paths}, "target_number_matches": {k: targets[k] for k in ids},
            "new_scientific_assessments": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cohort", "raw", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    rows = json.loads(checked_file(args.cohort, COHORT))["originals"]
    require(len(rows) == len({r["ordinal"] for r in rows}) == 11154, "Incomplete or duplicate cohort")
    pilot, = [r for r in rows if r["ordinal"] == PILOT]
    cohort = [pilot] if args.pilot else rows
    fields, bibliography = read_owners(args.raw, cohort)
    keys = {t["key"] for f in fields.values() for link in f["compiler_links"]
            for t in link["targets"] if t["key"] is not None}
    targets = read_targets(args.raw, keys)
    control = report([pilot], fields, targets, bibliography)
    require(control["originals"][0]["same_record_dois"] == ["10.1099/ijs.0.65593-0"],
            "Did not reproduce the #369 same-record canary")
    result = control
    if args.verified_pilot:
        saved = args.verified_pilot.read_bytes()
        require(saved == encoded(control), "Persisted pilot differs")
        result = report(cohort, fields, targets, bibliography)
        result["pilot_sha256"] = digest(saved)
    data = encoded(result)
    publish(args.out, data)
    print(digest(data), len(result["originals"]))


if __name__ == "__main__":
    main()
