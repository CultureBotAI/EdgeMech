"""Resolve September BacDive name owners and separately attributed LPSN bibliography, 2026-12-11."""

import csv
import io
import re
from collections import defaultdict

from catalog_bacdive_dois_20261209 import (
    containing_reference,
    doi_literals,
    pointer,
    ref_key,
    references,
    role_for,
    walk,
)

LPSN_PATH = ("Name and taxonomic classification", "LPSN")
DATABASE_DOI = "10.1099/ijsem.0.004332"


def gss_index(data):
    names = defaultdict(list)
    records = {}
    for line, row in enumerate(csv.DictReader(io.StringIO(data.decode(), newline="")), 2):
        rid = row["record_no"].strip()
        if not rid:
            continue
        if rid in records:
            raise ValueError("Duplicate GSS identifier")
        name = " ".join(v for k in ("genus_name", "sp_epithet", "subsp_epithet") if (v := row[k].strip()))
        records[rid] = dict(csv_record=line, name=name, status=row["status"], record_lnk=row["record_lnk"].strip(),
                            reference=row["reference"], authors=row["authors"])
        if name:
            names[name].append(rid)
    return names, records


def lineage(rid, records):
    """Replay the September resolver's bounded walk, retaining a dead-end's original ID."""
    seen = [rid]
    current = rid
    for _ in range(25):
        if "correct name" in records[current]["status"]:
            return current, seen, "direct_correct" if len(seen) == 1 else "redirected_correct"
        link = records[current]["record_lnk"]
        if not link or link in seen or link not in records:
            return rid, seen, "retained_noncurrent"
        seen.append(link)
        current = link
        if "correct name" in records[current]["status"]:
            return current, seen, "redirected_correct"
    return rid, seen, "retained_noncurrent"


def source_record(index, raw, target, names, gss):
    entries = references(raw)
    mentions = []
    for path, value in walk(raw):
        if not isinstance(value, str):
            continue
        refpath = containing_reference(path, entries)
        role = role_for(path, refpath)
        for token, start, end, key in doi_literals(value):
            mentions.append(dict(pointer=pointer(index, path), role=role, literal=token,
                                 key=key, span=[start, end], item=pointer(index, refpath) if refpath else None))
    block = raw.get(LPSN_PATH[0], {}).get(LPSN_PATH[1])
    block = block if isinstance(block, dict) else {}
    species = (block.get("species") or "").strip()
    field = "species" if species else "full scientific name"
    literal = block.get(field)
    name = species or " ".join(re.sub(r"<[^>]+>", "", literal or "").strip().split()[:2])
    hits = []
    for rid in names.get(name, ()):
        result, chain, route = lineage(rid, gss)
        hits.append(dict(source=rid, resolved=result, chain=chain, route=route))
    if len(hits) == 1:
        state = hits[0]["route"] if hits[0]["resolved"] == target else "different_target"
    else:
        state = "ambiguous_name" if hits else "no_name_match"
    owners = []
    base = (*LPSN_PATH, "@ref")
    if "@ref" in block:
        ref = block["@ref"]
        slots = [(base + (i,), value) for i, value in enumerate(ref)] if isinstance(ref, list) else [(base, ref)]
        for path, value in slots:
            key = ref_key(value)
            candidates = []
            for entry_path, entry in entries.items():
                if key is None or key != ref_key(entry.get("@id")):
                    continue
                item = pointer(index, entry_path)
                candidates.append(dict(pointer=item, raw_id=entry.get("@id"), doi_url=entry.get("doi/url"),
                                       pmid_values={k: v for k, v in entry.items()
                                                    if "pubmed" in k.lower() or "pmid" in k.lower()},
                                       doi_keys=[m["key"] for m in mentions
                                                 if m["item"] == item and m["role"] == "reference_doi"]))
            owners.append(dict(pointer=pointer(index, path), raw_id=value, candidates=candidates))
    return dict(raw_record_index=index, name_parent=pointer(index, LPSN_PATH) if block else None,
                name_field=pointer(index, (*LPSN_PATH, field)) if field in block else None,
                literal=literal, lookup_name=name, disposition=state, gss_matches=hits,
                field_references=owners, record_doi_occurrences=mentions)


def authority_fields(item):
    """Original named publications, list entries and emendations retain their distinct literal fields."""
    keys = ("publication_kind", "publication_text", "publication_doi", "publication_pmid",
            "ijsem_list_kind", "ijsem_list_text", "ijsem_list_doi", "ijsem_list_pmid")
    return {key: item[key] for key in keys if key in item}


def authority_record(item, expected):
    if str(item["id"]) != expected:
        raise ValueError("Archived LPSN cache has a different taxon identity")
    return dict(name=item.get("full_name"), proposed_as=item.get("proposed_as"),
                version=item.get("lpsn_version"), **authority_fields(item),
                emendations=[dict(index=i, **authority_fields(row)) for i, row in enumerate(item.get("emendations") or [])])
