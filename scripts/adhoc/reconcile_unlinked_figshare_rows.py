"""Check archived Figshare row identity for the previously unlinked BacDive cohort.

December 2026 citation provenance audit. Inputs are the frozen native strains,
Figshare v3 file, preceding occurrence TSV and archived LPSN JSON. Outputs are
an occurrence worksheet and source counts. The article cell is secondary.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import iter_records, nested_entries, raw_accessions

DATA = "048599da1ffb97831989d7021c7636d76e18cd9756d150ed62a632e816ed4f26"
COHORT = "281cbda3027e4c2ec4f6da13cedd5a94a3caf9b6093049cadd89071f4b3dae84"
AUTH = "0b7251fcf178192392502d40edfdef8a07d6f71e8134a1cd9ffc15c6193a3674"
BANKS = "ATCC CECT CCM CCUG CGMCC CIP DSM JCM KACC KCTC LMG NBRC NCIMB NRRL VKM".split()
COMPILER = re.compile(r"(?<![\w.])10\.1128/msphere\.00237-17(?![\w./-])", re.I)
CELLS = {"gram": "gram status", "motility": "motility", "shape": "cell shape"}


def norm(value):
    return " ".join(str(value or "").strip().casefold().split())


def designation(value, dataset=False):
    value = str(value or "").strip()
    key = re.sub(r"\s+", "", value).upper()
    if not key or key in {"T", "NA", "N/A", "UNKNOWN", "NOTINDICATED", "-"}:
        return set()
    return {key, key[:-1]} if dataset and len(key) > 2 and value.endswith("T") else {key}


def deposits(fields, dataset=False):
    result = set()
    for cell in fields:
        for token in re.split("[,;|]", cell):
            match = re.fullmatch(
                r"(" + "|".join(BANKS) + r")\s*=?\s*([A-Z0-9][A-Z0-9./-]*)",
                token.strip().upper(),
            )
            if match and re.search(r"\d", match[2]):
                code = match[2]
                if dataset and token.strip().endswith("T") and len(code) > 1:
                    code = code[:-1]
                result.add((match[1], code))
    return result


def banks(tokens):
    return {bank for bank, _ in tokens}


def conflicting(left, right):
    return any(
        not ({code for b, code in left if b == bank} & {code for b, code in right if b == bank})
        for bank in banks(left) & banks(right)
    )


def authority_index(directory):
    digest = hashlib.sha256()
    index = defaultdict(list)
    for path in sorted(directory.glob("*.json")):
        data = path.read_bytes()
        digest.update(f"{hashlib.sha256(data).hexdigest()}  {path.name}\n".encode())
        obj = json.loads(data)
        if isinstance(obj, dict) and obj.get("category") in {"species", "subspecies"}:
            index[norm(obj.get("full_name"))].append(obj)
    if digest.hexdigest() != AUTH:
        raise ValueError("Archived type-authority inventory changed")
    return index


def read_dataset(path, authorities, native_owners):
    if hashlib.sha256(path.read_bytes()).hexdigest() != DATA:
        raise ValueError("Different Figshare release")
    with path.open(encoding="latin-1", newline="") as stream:
        dataset = dict(enumerate(csv.DictReader(stream, delimiter="\t"), 1))
    by_deposit = defaultdict(set)
    by_authority_deposit = defaultdict(set)
    for n, row in dataset.items():
        row["name"] = norm(row["Genus name"] + " " + row["species name"])
        cell = [row["culture collection codes"]]
        row["deposits"] = deposits(cell, dataset=True)
        row["type_suffix_collision"] = False
        for bank, code in deposits(cell) - row["deposits"]:
            if (bank, code) in native_owners:
                base = (bank, code[:-1])
                if base in native_owners:
                    row["type_suffix_collision"] = True
                row["deposits"].discard(base)
                row["deposits"].add((bank, code))
        row["designations"] = designation(row["strain name"], dataset=True)
        for token in row["deposits"]:
            by_deposit[token].add(n)
        witnesses = []
        for obj in authorities.get(row["name"], []):
            ids = obj.get("type_strain_names") or []
            ids = ids if isinstance(ids, list) else [ids]
            keys = deposits(ids)
            common = row["deposits"] & keys
            if len(banks(common)) < 2 or conflicting(row["deposits"], keys):
                continue
            authority_labels = set().union(*(designation(value) for value in ids))
            witnesses.append((str(obj["id"]), keys, authority_labels))
            for token in keys:
                by_authority_deposit[token].add(n)
        row["authorities"] = witnesses
    return dataset, by_deposit, by_authority_deposit


def cohort(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != COHORT:
        raise ValueError("Different upstream occurrence table")
    source = defaultdict(list)
    peers = defaultdict(set)
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            pointers = row["compiler_field_pointers"].split("|")
            indices = {int(p.split("/")[1]) for p in pointers}
            if len(indices) != 1:
                raise ValueError("Source original spans multiple native records")
            index = indices.pop()
            if row["dataset_row"]:
                peers[index].add(int(row["dataset_row"]))
            else:
                source[index].append(row)
    if sum(map(len, source.values())) != 7556:
        raise ValueError("Wrong unlinked population")
    return source, peers


def native_records(path, wanted):
    owners = defaultdict(set)
    selected = {}
    for index, record in iter_records(path):
        accessions = deposits([value for _, value, _ in raw_accessions(record, index)])
        for key in accessions:
            owners[key].add(index)
        if index in wanted:
            selected[index] = (record, accessions)
    if selected.keys() != wanted:
        raise ValueError("Missing native records")
    return selected, owners


def row_identity(index, record, raw_dep, owners, dataset, lookup, authority_lookup, peers):
    names = list(nested_entries(record, "Name and taxonomic classification", f"/{index}"))
    raw_names = {norm(n["species"]) for _, n in names if n.get("species")}
    raw_des = set().union(*(designation(n.get("strain designation")) for _, n in names))
    reliable = {d for d in raw_dep if owners[d] == {index}}
    direct = set().union(*(lookup.get(d, set()) for d in raw_dep))
    via_type = set().union(*(authority_lookup.get(d, set()) for d in reliable))
    plausible = {}
    designation_conflicts = set()
    for number in sorted(direct | via_type | peers):
        row = dataset[number]
        if row["type_suffix_collision"] or conflicting(raw_dep, row["deposits"]):
            continue
        shared = reliable & row["deposits"]
        same_designation = raw_des & row["designations"]
        # A collection code repeated as the designation supplies only one identity.
        same_designation -= {bank + code for bank, code in raw_dep | row["deposits"]}
        routes = []
        if len(banks(shared)) >= 2:
            routes.append("two_independent_collection_banks")
        if shared and same_designation and row["name"] in raw_names:
            routes.append("species_designation_collection")
        auth_ids = []
        reconciled_names = False
        for authority, type_dep, labels in row["authorities"]:
            if len(banks(type_dep & reliable)) >= 2 and not conflicting(raw_dep, type_dep):
                auth_ids.append(authority)
                if labels & raw_des and labels & row["designations"]:
                    reconciled_names = True
        if auth_ids:
            routes.append("two_collection_banks_on_each_side_of_named_type")
        if routes:
            if raw_des and row["designations"] and not (same_designation or reconciled_names):
                designation_conflicts.add(number)
                continue
            plausible[number] = (routes, shared, auth_ids)
    if len(peers) > 1 or len(plausible) > 1 or (plausible and designation_conflicts):
        status = "competing_rows"
    elif designation_conflicts:
        status = "unreconciled_designations"
    elif not plausible:
        status = "insufficient_independent_identity" if direct or via_type or peers else "no_accession_candidate"
    else:
        number, = plausible
        if peers and peers != {number}:
            status = "differs_from_prior_record_row"
        else:
            routes, shared, auth_ids = plausible[number]
            return number, "|".join(routes), shared, auth_ids, sorted(plausible)
    return None, status, set(), [], sorted(plausible or (direct | via_type | peers))


def native_field(record, index, pointer):
    parts = pointer.split("/")[1:]
    if int(parts.pop(0)) != index:
        raise ValueError("Field pointer belongs to another record")
    node = record
    for part in parts[:-1]:
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[int(part)] if isinstance(node, list) else node[part]
    value = node[parts[-1]]
    refs = node.get("@ref", [])
    ids = {str(i) for i in (refs if isinstance(refs, list) else [refs])}
    by_id = defaultdict(list)
    for path, entry in nested_entries(record, "Reference", f"/{index}"):
        by_id[str(entry.get("@id"))].append((path, entry))
    owned = []
    for rid in sorted(ids):
        entries = by_id.get(rid, [])
        if len(entries) == 1:
            path, entry = entries[0]
            if COMPILER.search(str(entry.get("doi/url", ""))):
                owned.append(path)
    return value, owned


def compare(family, values, cell):
    vals = {norm(v) for v in values}
    if len(vals) != 1:
        return "inconsistent_native_fields"
    raw, = vals
    source = norm(cell)
    if family == "gram":
        if source in {"positive", "negative"} and raw in {"positive", "negative"}:
            return "agrees" if source == raw else "opposite_sign"
    elif family == "motility":
        sign = {"motile": "yes", "motile, but unspecified structure": "yes", "non-motile": "no"}.get(source)
        if sign and raw in {"yes", "no"}:
            return "agrees" if sign == raw else "opposite_sign"
        if source == "gliding":
            return "named_movement_only"
        if source in {"flagella", "flagellum"}:
            return "structure_only"
    elif family == "shape":
        if re.fullmatch("[a-z]+(?:-shaped)?", raw) and re.fullmatch("[a-z]+(?:-shaped)?", source):
            if raw.removesuffix("-shaped") == source.removesuffix("-shaped"):
                return "agrees"
    return "missing_or_not_literal_agreement"


def run(args):
    source, peers = cohort(args.cohort)
    if args.ordinal:
        source = {i: [r for r in rs if int(r["ordinal"]) == args.ordinal] for i, rs in source.items()}
        source = {i: rs for i, rs in source.items() if rs}
        if sum(map(len, source.values())) != 1:
            raise ValueError("Pilot must identify one unresolved original")
    records, owners = native_records(args.native, set(source))
    dataset, lookup, type_lookup = read_dataset(args.dataset, authority_index(args.authorities), owners)
    result = []
    for index, group in source.items():
        record, accessions = records[index]
        number, route, shared, auth_ids, candidates = row_identity(
            index, record, accessions, owners, dataset, lookup, type_lookup, peers[index]
        )
        names = [n for _, n in nested_entries(record, "Name and taxonomic classification", f"/{index}")]
        for original in group:
            fields = [native_field(record, index, p) for p in original["compiler_field_pointers"].split("|")]
            values = [val for val, _ in fields]
            refs = sorted({ref for _, links in fields for ref in links})
            family = original["family"]
            cell = dataset[number][CELLS[family]] if number else ""
            state = compare(family, values, cell) if number else "row_unresolved"
            result.append(dict(
                ordinal=int(original["ordinal"]), occurrence_id=original["occurrence_id"], row_sha256=original["row_sha256"],
                raw_index=index, bacdive_id=record["General"]["BacDive-ID"], family=family,
                prior_disposition=original["source_disposition"], peer_dataset_rows="|".join(map(str,sorted(peers[index]))),
                dataset_row=number or "", identity_result=route, candidate_rows="|".join(map(str,candidates)),
                unique_shared_accessions="|".join(f"{b} {v}" for b,v in sorted(shared)),
                lpsn_witnesses="|".join(auth_ids), field_pointers=original["compiler_field_pointers"],
                compiler_reference_items="|".join(refs), every_field_binds_compiler=int(all(links for _,links in fields)),
                native_field_values="|".join(sorted({str(v) for v in values})), source_field_cell=cell, field_comparison=state,
                secondary_article_cell=dataset[number]["article doi"] if number else "",
                native_species="|".join(sorted({str(n["species"]) for n in names if n.get("species")})),
                native_designations="|".join(sorted({str(n["strain designation"]) for n in names if n.get("strain designation")})),
                dataset_species=dataset[number]["name"] if number else "",
                dataset_designation=dataset[number]["strain name"] if number else "",
                dataset_collection=dataset[number]["culture collection codes"] if number else "",
            ))
    return sorted(result, key=lambda row: row["ordinal"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cohort", "dataset", "native", "authorities", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    output = run(args)
    with tempfile.NamedTemporaryFile(mode="w", newline="", dir=args.out.parent) as f:
        writer = csv.DictWriter(f, output[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, args.out)
    print(json.dumps(dict(Counter(row["field_comparison"] for row in output)), sort_keys=True))


if __name__ == "__main__":
    main()
