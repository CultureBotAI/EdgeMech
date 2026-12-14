"""Bind a BacDive cell-shape field to its own publication references (2026-12-09).

The caller supplies one record from the frozen iter_records stream, an immutable
DOI catalog, attributed malformed leads and an exact field-specific alias map.
Return private source observations for the EdgeMech cell-shape citation pilot.
"""
from collections import defaultdict
from copy import deepcopy

from verify_bacdive_citation_sidecars_20261208 import nested_entries


def _key(value):
    """Mirror the catalog's numeric ID equality while keeping the original JSON value."""
    if type(value) not in (str, int):
        return None
    text = str(value).strip()
    if not text.isascii() or not text.isdigit():
        return None
    return text.lstrip("0") or "0"


def _fields(raw, index):
    for base, morph in nested_entries(raw, "Morphology", f"/{index}"):
        cell = morph.get("cell morphology")
        root = base + "/cell morphology"
        if isinstance(cell, dict):
            # The producer also accepts a scalar array or a repeated-key object
            # at the leaf of a singleton cell-morphology section.
            value = cell.get("cell shape")
            leaf = root + "/cell shape"
            for ptr, item in ([(f"{leaf}/{i}", x) for i, x in enumerate(value)]
                              if isinstance(value, list) else [(leaf, value)]):
                if isinstance(item, str):
                    yield ptr, item, root, cell
                elif isinstance(item, dict) and isinstance(item.get("cell shape"), str):
                    yield ptr + "/cell shape", item["cell shape"], ptr, item
        elif isinstance(cell, list):
            for i, item in enumerate(cell):
                prefix = f"{root}/{i}"
                # Only one further list is flattened by the original producer.
                for owner, obj in ([(f"{prefix}/{j}", e) for j, e in enumerate(item)]
                                   if isinstance(item, list) else [(prefix, item)]):
                    if isinstance(obj, dict) and isinstance(obj.get("cell shape"), str):
                        yield owner + "/cell shape", obj["cell shape"], owner, obj


def _owner_refs(owner, pointer):
    if "@ref" not in owner:
        return []
    value = owner["@ref"]
    if isinstance(value, list):
        return [(f"{pointer}/@ref/{i}", item) for i, item in enumerate(value)]
    return [(pointer + "/@ref", value)]


def _literal_at(entry, base, pointer, start, end):
    if not pointer.startswith(base + "/"):
        raise ValueError("DOI occurrence outside selected reference")
    value = entry
    for component in pointer[len(base) + 1:].split("/"):
        key = component.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    if not isinstance(value, str) or not 0 <= start < end <= len(value):
        raise ValueError("Invalid reference DOI span")
    return value[start:end]


def _reference_entries(raw, index, wanted, catalog):
    groups = defaultdict(list)
    by_pointer = {}
    for ptr, entry in nested_entries(raw, "Reference", f"/{index}"):
        key = _key(entry.get("@id"))
        if key is None or key not in wanted:
            continue
        item = {"reference_pointer": ptr, "reference_id": key, "raw_reference_id": entry["@id"],
                "doi_occurrences": []}
        groups[key].append(item)
        by_pointer[ptr] = entry, item
    if not by_pointer:
        return groups
    query = """SELECT reference_pointer, reference_id, pointer, role, raw_token, normalized_doi,
                      start_char, end_char FROM doi_occurrences WHERE record_index=?
               ORDER BY pointer, start_char, end_char, role, raw_token"""
    for ref, key, ptr, role, token, normalized, start, end in catalog.execute(query, (index,)):
        if ref not in by_pointer:
            continue
        entry, result = by_pointer[ref]
        if key != result["reference_id"] or token != _literal_at(entry, ref, ptr, start, end):
            raise ValueError("Catalog reference identity or literal differs from raw record")
        result["doi_occurrences"].append({"pointer": ptr, "role": role, "raw_token": token,
                                          "normalized_doi": normalized, "start_char": start, "end_char": end})
    return groups


def shape_bindings(raw, record_index, catalog_db, malformed_by_index, aliases):
    """Return all literal-matching shape observations, grouped by released object CURIE."""
    fields = [(ptr, value, owner, _owner_refs(obj, owner), aliases[value.strip()])
              for ptr, value, owner, obj in _fields(raw, record_index) if value.strip() in aliases and value.strip()]
    if not fields:
        return {}
    strain = raw["General"]["BacDive-ID"]
    bound = catalog_db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (record_index,)).fetchone()
    if type(strain) is not int or bound is None or bound[0] != strain:
        raise ValueError("Raw record does not match its catalog strain")
    wanted = {_key(value) for _, _, _, refs, _ in fields for _, value in refs} - {None}
    groups = _reference_entries(raw, record_index, wanted, catalog_db)
    malformed = malformed_by_index.get(record_index, malformed_by_index.get((record_index, strain), ()))
    observations = defaultdict(list)
    for ptr, value, owner, refs, curie in fields:
        links, linked_entries = [], set()
        for ref_ptr, raw_id in refs:
            key = _key(raw_id)
            entries = groups.get(key, [])
            state = ("invalid" if key is None else "missing" if not entries else
                     "unique" if len(entries) == 1 else "duplicate")
            links.append({"ref_pointer": ref_ptr, "raw_reference_id": deepcopy(raw_id),
                          "reference_id": key, "resolution": state, "entries": deepcopy(entries)})
            linked_entries.update(entry["reference_pointer"] for entry in entries)
        external = [deepcopy(lead) for lead in malformed
                    if lead["source_reference_pointer"] in linked_entries]
        observations[curie].append({"field_pointer": ptr, "raw_shape": value, "owner_pointer": owner,
                                    "reference_links": links, "external_malformed_leads": external})
    return dict(observations)


def has_linked_literal(observation):
    """Whether a unique reference entry contains a typed bibliographic literal."""
    return any(doi["role"] in {"reference_doi", "bibliography_doi"}
               for link in observation["reference_links"] if link["resolution"] == "unique"
               for entry in link["entries"] for doi in entry["doi_occurrences"])
