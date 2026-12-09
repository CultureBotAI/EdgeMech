"""Project only taxonomic fields and bibliographic identifiers from pinned raw for #354, 2026-12-09."""

from collections import defaultdict

from bacdive_shape_references_20261209 import _key, _owner_refs
from pilot_bacdive_taxonomic_classification_owner_20261209 import CLASSIFICATION, REGISTRY
from summarize_bacdive_shape_reference_metadata_20261209 import at, metadata
from verify_bacdive_citation_sidecars_20261208 import nested_entries


def field_pointer(base, key):
    return base + "/" + str(key).replace("~", "~0").replace("/", "~1")


def pmid_observations(entry, pointer):
    observations = []
    for key, value in entry.items():
        for pos, item in enumerate(value if isinstance(value, list) else [value]):
            _, matches, _ = metadata({key: item})
            target = field_pointer(pointer, key)
            if isinstance(value, list):
                target = field_pointer(target, pos)
            observations.extend(
                {"pointer": target, "pmid": ident} for ident in sorted(matches.get(key, []))
            )
    return observations


def bibliographic_source(raw, index, db):
    inventory = []
    reference_dois = defaultdict(list)
    for ptr, role, token, start, end, doi, ref in db.execute(
        """SELECT pointer,role,raw_token,start_char,end_char,normalized_doi,reference_pointer
           FROM doi_occurrences WHERE record_index=? ORDER BY pointer,start_char,end_char,role""",
        (index,),
    ):
        value = at(raw, index, ptr)
        if (
            not isinstance(value, str)
            or value[start:end] != token
            or not (0 <= start < end <= len(value))
        ):
            raise ValueError("Catalog DOI span differs from the raw record")
        inventory.append(dict(pointer=ptr, role=role, doi=doi, literal=token, start=start, end=end))
        if ref is not None and role == "reference_doi":
            reference_dois[ref].append(len(inventory) - 1)
    references = defaultdict(list)
    for ptr, entry in nested_entries(raw, "Reference", f"/{index}"):
        key = _key(entry.get("@id"))
        if key is not None:
            references[key].append(
                dict(
                    pointer=ptr,
                    raw_id=entry["@id"],
                    doi_indices=reference_dois[ptr],
                    pmids=pmid_observations(entry, ptr),
                )
            )

    def links(owner, path):
        result = []
        for ptr, raw_id in _owner_refs(owner, path):
            key = _key(raw_id)
            entries = references.get(key, [])
            state = (
                "invalid"
                if key is None
                else "missing"
                if not entries
                else "unique"
                if len(entries) == 1
                else "ambiguous"
            )
            result.append(
                dict(
                    pointer=ptr, raw_id=raw_id, reference_id=key, resolution=state, entries=entries
                )
            )
        return result

    classifications = [
        dict(
            owner=ptr,
            species=owner.get("species") if isinstance(owner.get("species"), str) else None,
            species_pointer=ptr + "/species" if "species" in owner else None,
            links=links(owner, ptr),
        )
        for ptr, owner in nested_entries(raw, CLASSIFICATION, f"/{index}")
    ]
    numeric = [
        dict(
            owner=ptr,
            id=entry.get("NCBI tax id"),
            id_pointer=ptr + "/NCBI tax id",
            level=entry.get("Matching level"),
            links=links(entry, ptr),
        )
        for ptr, entry in nested_entries(raw["General"], "NCBI tax id", f"/{index}/General")
    ]
    return dict(
        record_index=index,
        bacdive_id=raw["General"]["BacDive-ID"],
        numeric=numeric,
        classification=classifications,
        record_doi_inventory=inventory,
    )


def reference_identifiers(owners, inventory):
    identifiers = {"doi": set(), "registry_doi": set(), "pmid": set()}
    for owner in owners:
        for link in owner["links"]:
            if link["resolution"] == "unique":
                (entry,) = link["entries"]
                for i in entry["doi_indices"]:
                    doi = inventory[i]["doi"]
                    identifiers["registry_doi" if doi == REGISTRY else "doi"].add(doi)
                identifiers["pmid"].update(p["pmid"] for p in entry["pmids"])
    return {kind: sorted(values) for kind, values in identifiers.items()}


def assess(row, producer, nodes, raw, raw_indices):
    """All indices refer to the separate authenticated record or to the release-node list."""
    target = row["target"]
    numeric = []
    names = []
    reason = None
    if row["bacdive_id"] is None:
        reason = "subject_without_direct_bacdive_id"
    elif row["source"] != "infores:bacdive":
        reason = "not_bacdive_primary_source"
    elif (row["predicate"], row["relation"]) != ("biolink:subclass_of", "rdfs:subClassOf"):
        reason = "noncanonical_predicate_or_relation"
    elif len(producer) != 1:
        reason = "producer_missing" if not producer else "producer_ambiguous"
    elif len(raw_indices) != 1:
        reason = "raw_missing" if not raw_indices else "raw_ambiguous"
    if raw is not None:
        numeric = [
            i
            for i, e in enumerate(raw["numeric"])
            if type(e["id"]) in (int, str) and str(e["id"]) == target
        ]
        if len(nodes) == 1 and nodes[0]["category"] == "biolink:OrganismTaxon" and nodes[0]["name"]:
            names = [
                i for i, e in enumerate(raw["classification"]) if e["species"] == nodes[0]["name"]
            ]
    graph_and_record = reason is None
    if graph_and_record:
        if len(numeric) != 1:
            reason = "numeric_no_match" if not numeric else "numeric_ambiguous"
        elif len(nodes) != 1:
            reason = "release_node_missing" if not nodes else "release_node_ambiguous"
        elif nodes[0]["category"] != "biolink:OrganismTaxon":
            reason = "release_node_wrong_category"
        elif len(names) != 1:
            reason = "name_no_exact_match" if not names else "name_ambiguous"
        else:
            reason = "exact_numeric_and_taxon_name"
    empty = {"doi": [], "registry_doi": [], "pmid": []}
    name_ids = (
        reference_identifiers([raw["classification"][names[0]]], raw["record_doi_inventory"])
        if graph_and_record and len(names) == 1
        else empty
    )
    assignment_ids = (
        reference_identifiers([raw["numeric"][numeric[0]]], raw["record_doi_inventory"])
        if graph_and_record and len(numeric) == 1
        else empty
    )
    return dict(
        disposition=reason,
        matching_numeric_indices=numeric,
        exact_species_indices=names,
        release_producer_raw_bound=graph_and_record,
        numeric_levels=[raw["numeric"][i]["level"] for i in numeric],
        name_owner_identifiers=name_ids,
        numeric_owner_identifiers=assignment_ids,
    )
