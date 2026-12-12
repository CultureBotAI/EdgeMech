"""Recover original-article identities under a documented type-strain name change.

EdgeMech #321, 2026-12-12. Read the private 775-record census comparison, raw
BacDive, Figshare, LPSN and exact-791 ledger. Write private pilot/full JSON.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from match_barberan_record_identities_20261212 import (
    CENSUS,
    DATASET,
    FIELDS,
    GROUPS,
    INDEX,
    PINS,
    db_image,
    pinned,
)
from match_compact_type_deposits_20261209 import CompactCompilation
from match_ijsem_shape_source_rows_20261209 import (
    COLLECTIONS,
    COMPILATION,
    deposits,
    exact,
    original_doi,
)
from prepare_bacdive_citation_20261208 import encoded, save_once
from trace_compilation_gram_dois_20261210 import identity, private_bytes, raw_identities
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, require

PRIOR = "barberan-source-record-identity-775-20261212/full.json"
REGISTRY = "lpsn-complete-cache-mentions-20261210/source-records.json"
CURRENT = "task197-census-300-20261212/handoff/exact-791.tsv"
PILOT_SHA = "feec59e5509c6b2258196d03fd2934009bb420352cef75ff5210c0a5bc48a8fd"
INPUTS = {
    PRIOR: "ded9b31c63ad3184a7199dbf9bc22dfeda7a522b6af2ba9bed131d036a953d91",
    REGISTRY: "7e8f7f122a0daaf61f088bc6f6bbe40eb680f826ff4f249e79e8c0f71af365d4",
    CURRENT: "1c2207ba5560cf34bec957a9c535a4eb51612248cb6306b75e0964b16faf6117",
    "lpsn_gss.csv": "31cb2ac2d4eaf965a92a02ad28a39cfece141f703b17815b4223ac091ea603f3",
}


def checked(path, sha):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == sha, f"Input changed: {path}")
    return data


def registry_index(raw):
    result = defaultdict(set)
    data = checked(raw / "lpsn_gss.csv", INPUTS["lpsn_gss.csv"])
    for row in csv.DictReader(io.StringIO(data.decode("utf-8-sig"))):
        if row["sp_epithet"] and not row["subsp_epithet"]:
            result[exact(row["genus_name"] + " " + row["sp_epithet"])].add(int(row["record_no"]))
    return result


def registry_witness(current, earlier, fields, name, source):
    """Require reciprocal name linkage, the original publication and four-way deposit agreement."""
    if (current["id"] == earlier["id"] or current.get("basonym_id") != earlier["id"]
            or earlier.get("lpsn_correct_name_id") != current["id"]):
        return "no_reciprocal_basonym", {}
    doi = original_doi(fields["article doi"])
    if not doi or doi == COMPILATION or doi != original_doi(earlier.get("publication_doi") or ""):
        return "original_publication_disagrees", {}
    designation = exact(name.get("strain_designation"))
    type_lists = [item.get("type_strain_names") or [] for item in (current, earlier)]
    if (not designation or designation != exact(fields["strain name"])
            or any(designation not in {exact(k) for k in names} for names in type_lists)
            or [exact(t["value"]) for t in source["type_status"]] != ["yes"]):
        return "type_designation_unconfirmed", {}
    raw_codes = set().union(*(deposits(f["literal"], False) for f in source["raw_collection_fields"]))
    shared = raw_codes & deposits(fields["culture collection codes"], True)
    for names in type_lists:
        shared &= set(names)
    banks = {token.split(" ", 1)[0] for token in shared} & COLLECTIONS
    if len(banks) < 2:
        return "fewer_than_two_shared_collection_banks", {}
    return "supported", dict(doi=doi, basonym_record_id=earlier["id"], current_name_record_id=current["id"],
                             current_name_publication=current.get("publication_doi"),
                             strain=name["strain_designation"], deposits=sorted(shared))


def compare(prior, source, table, owners, aliases, index, pins, raw):
    name, = source["raw_identity"]
    number, = prior["identity_candidate_data_rows"]
    fields = table.rows[number]
    labels = [exact(name["species"]), table.species(fields)]
    result = {k: prior[k] for k in ("record_pointer", "bacdive_id", "outside_originals")}
    result.update(figshare_data_row=number, raw_species=name["species"],
                  figshare_species=fields["Genus name"] + " " + fields["species name"])
    candidates = [index.get(label, set()) for label in labels]
    if any(len(ids) != 1 for ids in candidates):
        return dict(result, state="missing_or_ambiguous_registry_name")
    entries = []
    for label, ids in zip(labels, candidates, strict=True):
        identifier, = ids
        if identifier not in pins:
            return dict(result, state="registry_record_unavailable")
        item = json.loads(checked(raw / "lpsn/api_cache" / f"{identifier}.json", pins[identifier]))
        require(item["id"] == identifier, "Registry record ID mismatch")
        if exact(item.get("full_name")) != label:
            return dict(result, state="registry_full_name_disagrees")
        entries.append(item)
    state, witness = registry_witness(*entries, fields, name, source)
    if state != "supported":
        return dict(result, state=state)
    # Verify the original row again, allowing only the registry-attested name substitution.
    bridged = dict(source, raw_identity=[dict(name, species=result["figshare_species"])])
    state, candidates, match = identity(table, bridged, owners, aliases)
    if not match or match["dataset_row"] != number or [r["data_row"] for r in candidates] != [number]:
        return dict(result, state="strain_replay_unresolved", replay_state=state)
    return dict(result, state="supported", witness=witness, source_identity=source, figshare_fields=fields,
                registry_sha256=[pins[r["id"]] for r in entries])


def census_rows(data):
    return {int(n): (occ, sha, role) for n, occ, sha, role in csv.reader(
        io.StringIO(data.decode()), delimiter="\t")}


def bind_originals(root, rows):
    groups = {g["predicate"] for g in json.loads(pinned(root, GROUPS))["groups"]
              if g["source"] == "infores:bacdive" and g["authored"] == 0}
    before = census_rows(pinned(root, CENSUS))
    after = census_rows(checked(root / CURRENT, INPUTS[CURRENT]))
    require(len(before) == 775 and len(after) == 791 and before.items() <= after.items(), "Census mismatch")
    approved = {row["record_pointer"]: row for row in rows if row["state"] == "supported"}
    hits = defaultdict(list)
    with closing(db_image(root, INDEX)) as db:
        for n, occ, sha, pred, ptr in db.execute(
            "SELECT ordinal,occurrence_id,row_sha256,predicate,record_pointer FROM originals "
            "WHERE doi=? AND map_status='matched_unique_position' ORDER BY ordinal", (COMPILATION,)
        ):
            if ptr in approved and n not in before and pred in groups:
                if n in after:
                    require(after[n][:2] == (occ, sha), "Census identity mismatch")
                hits[ptr].append(dict(ordinal=n, occurrence_id=occ, row_sha256=sha, predicate=pred,
                                      enrolled_at_791=n in after))
    for ptr, row in approved.items():
        require(len(hits[ptr]) == row["outside_originals"], "Predecessor membership differs")
        row["originals"] = hits[ptr]


def measure(root, raw, out, phase):
    previous = None
    if phase == "full":
        previous = private_bytes(out / "pilot.json")
        require(hashlib.sha256(previous).hexdigest() == PILOT_SHA, "Invalid saved pilot")
    prior = json.loads(checked(root / PRIOR, INPUTS[PRIOR]))
    candidates = [r for r in prior["records"] if r["identity_status"] == "taxon_name_unmatched"]
    require(len(candidates) == 445, "Unexpected name-mismatch cohort")
    if phase == "pilot":
        candidates = [r for r in candidates if r["record_pointer"] == "/54"]
    pins = {int(r["record_no"]): r["sha256"] for r in json.loads(checked(root / REGISTRY, INPUTS[REGISTRY]))
            if r["state"] == "present"}
    index = registry_index(raw)
    table = CompactCompilation.read(io.BytesIO(pinned(root, DATASET)), fields=FIELDS)
    selected = {int(r["record_pointer"][1:]): dict(bacdive_id=r["bacdive_id"], observations={}) for r in candidates}
    sources, owners, aliases = raw_identities(raw / "bacdive_strains.json", selected)
    rows = [compare(r, sources[int(r["record_pointer"][1:])], table, owners, aliases, index, pins, raw)
            for r in candidates]
    bind_originals(root, rows)
    pilot, = [r for r in rows if r["record_pointer"] == "/54"]
    require(pilot["state"] == "supported" and pilot["figshare_data_row"] == 903
            and pilot["witness"]["doi"] == "10.1099/ijs.0.031773-0", "Control failed")
    result = dict(inputs={**INPUTS, **{k: PINS[k] for k in (DATASET, INDEX, GROUPS, CENSUS)},
                          "bacdive_strains.json": RAW_SHA}, rows=rows, record_counts=Counter(r["state"] for r in rows))
    if previous is not None:
        require(encoded(dict(result, rows=[pilot], record_counts={"supported": 1})) == previous,
                "Persisted positive control differs")
        result["pilot_sha256"] = hashlib.sha256(previous).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for option in ("root", "raw", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    data = encoded(measure(args.root, args.raw, args.out, args.phase))
    target = args.out / (args.phase + ".json")
    save_once(target, data)
    require(private_bytes(target) == data, "Persisted result differs")
    print(hashlib.sha256(data).hexdigest())
