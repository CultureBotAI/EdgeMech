"""Independently reopen #354 cohort streams, original release and source-control case; 2026-12-09."""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from kg_microbe_curation.identity import occurrence_id
from link_bacdive_cell_shape_citations_20261209 import (
    CATALOG,
    FINALIZER,
    FINGERPRINT,
    RAW_SHA,
    RELEASE,
    SCOPE,
    VERIFIER,
    checked,
    digest,
    encoded,
    is_eligible,
    iter_records,
    masks,
    save_once,
)
from pilot_bacdive_taxonomic_classification_owner_20261209 import verified_catalog
from summarize_bacdive_shape_reference_metadata_20261209 import at

OLD = "2a5e245c435f1cd577416b822b01a99a992a16d0c0c37bf0885a861e2d86e872"
CONTROL = 3451221
REGISTRY = "10.1099/ijsem.0.004332"
MEMBER = "merged-kg_edges.tsv"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def items(data):
    with gzip.GzipFile(fileobj=BytesIO(data), mode="rb") as stream:
        for line in stream:
            yield json.loads(line)


def identifiers(owners, inventory):
    keys = {"doi": set(), "registry_doi": set(), "pmid": set()}
    for owner in owners:
        for link in owner["links"]:
            entries = link["entries"]
            if len(entries) != 1:
                continue
            for i in entries[0]["doi_indices"]:
                obs = inventory[i]
                require(
                    obs["role"] == "reference_doi"
                    and obs["pointer"].startswith(entries[0]["pointer"] + "/"),
                    "DOI literal outside selected reference",
                )
                key = obs["doi"]
                keys["registry_doi" if key == REGISTRY else "doi"].add(key)
            keys["pmid"].update(p["pmid"] for p in entries[0]["pmids"])
    return {k: sorted(v) for k, v in keys.items()}


def raw_reference_key(value):
    if type(value) in (int, str) and re.fullmatch(r"[0-9]+", str(value).strip()):
        return str(value).strip().lstrip("0") or "0"
    return None


def expected_pmids(fields, pointer):
    observations = []
    for label, value in fields.items():
        if label == "@id":
            continue
        key = re.sub("[^a-z0-9]", "", label.lower())
        path = pointer + "/" + label.replace("~", "~0").replace("/", "~1")
        for n, scalar in enumerate(value if isinstance(value, list) else [value]):
            if type(scalar) not in (str, int):
                continue
            token = str(scalar).strip()
            ids = set(re.findall(r"\bPMID\s*:\s*([1-9][0-9]{0,7})(?![\w.-])", token, re.I))
            if key in {"pmid", "pubmed", "pubmedid", "pubmedidentifier"} and re.fullmatch(
                r"[1-9][0-9]{0,7}", token
            ):
                ids.add(token)
            if re.match(r"^https?://", token, re.I) and not any(c.isspace() for c in token):
                try:
                    url = urlsplit(token)
                    host = (url.hostname or "").lower().rstrip(".")
                except ValueError:
                    host = ""
                routes = {
                    "pubmed.ncbi.nlm.nih.gov": "/",
                    "ncbi.nlm.nih.gov": "/pubmed/",
                    "www.ncbi.nlm.nih.gov": "/pubmed/",
                }
                if host in routes and url.username is None and url.password is None:
                    match = re.fullmatch(routes[host] + r"([1-9][0-9]{0,7})/?", url.path)
                    if match:
                        ids.add(match[1])
            dest = f"{path}/{n}" if isinstance(value, list) else path
            observations.extend(dict(pointer=dest, pmid=ident) for ident in sorted(ids))
    return observations


def source_replay(raw, record, db):
    index = record["record_index"]
    require(raw["General"]["BacDive-ID"] == record["bacdive_id"], "Wrong strain")
    original = []
    doi_indices = defaultdict(list)
    for ptr, role, literal, start, end, doi, reference in db.execute(
        """SELECT pointer,role,raw_token,start_char,end_char,normalized_doi,reference_pointer
           FROM doi_occurrences WHERE record_index=? ORDER BY pointer,start_char,end_char,role,raw_token""",
        (index,),
    ):
        t = at(raw, index, ptr)
        require(
            isinstance(t, str) and 0 <= start < end <= len(t) and t[start:end] == literal,
            "Different original DOI literal or character span",
        )
        if reference is not None and role == "reference_doi":
            doi_indices[reference].append(len(original))
        original.append(
            dict(pointer=ptr, role=role, literal=literal, start=start, end=end, doi=doi)
        )
    require(
        record["record_doi_inventory"] == original,
        "Incomplete or changed authenticated DOI inventory",
    )
    entries = raw.get("Reference", [])
    parts = (
        [("/Reference", entries)]
        if isinstance(entries, dict)
        else [(f"/Reference/{i}", v) for i, v in enumerate(entries) if isinstance(v, dict)]
        if isinstance(entries, list)
        else []
    )
    entries_by_id = defaultdict(list)
    for ref, item in parts:
        val = item.get("@id")
        key = raw_reference_key(val)
        if key is not None:
            entries_by_id[key].append(f"/{index}{ref}")
    for kind, container, key, base in [
        ("numeric", raw["General"], "NCBI tax id", f"/{index}/General/NCBI tax id"),
        (
            "classification",
            raw,
            "Name and taxonomic classification",
            f"/{index}/Name and taxonomic classification",
        ),
    ]:
        value = container.get(key)
        expected = (
            [base]
            if isinstance(value, dict)
            else [f"{base}/{i}" for i, obj in enumerate(value) if isinstance(obj, dict)]
            if isinstance(value, list)
            else []
        )
        require(
            [o["owner"] for o in record[kind]] == expected, "Missing original taxonomic field owner"
        )
        for owner in record[kind]:
            obj = at(raw, index, owner["owner"])
            if kind == "numeric":
                require(
                    obj.get("NCBI tax id") == owner["id"]
                    and type(obj.get("NCBI tax id")) is type(owner["id"])
                    and owner["id_pointer"] == owner["owner"] + "/NCBI tax id"
                    and obj.get("Matching level") == owner["level"],
                    "Wrong numeric field",
                )
            else:
                species = obj.get("species")
                require(
                    (species if isinstance(species, str) else None) == owner["species"]
                    and owner["species_pointer"]
                    == (owner["owner"] + "/species" if "species" in obj else None),
                    "Wrong raw species",
                )
            orig = obj.get("@ref")
            raw_ids = orig if isinstance(orig, list) else [orig] if "@ref" in obj else []
            require(
                [link["raw_id"] for link in owner["links"]] == raw_ids, "Missing raw owner link"
            )
            for pos, link in enumerate(owner["links"]):
                path = owner["owner"] + "/@ref" + (f"/{pos}" if isinstance(orig, list) else "")
                key = raw_reference_key(raw_ids[pos])
                require(
                    link["pointer"] == path
                    and type(raw_ids[pos]) is type(link["raw_id"])
                    and link["reference_id"] == key,
                    "Changed raw reference ID or owner pointer",
                )
                ptrs = [e["pointer"] for e in link["entries"]]
                require(ptrs == entries_by_id.get(key, []), "Reference set differs")
                state = (
                    "invalid"
                    if key is None
                    else "missing"
                    if not ptrs
                    else "unique"
                    if len(ptrs) == 1
                    else "ambiguous"
                )
                require(link["resolution"] == state, "Wrong reference resolution")
                for entry in link["entries"]:
                    actual = at(raw, index, entry["pointer"])
                    require(
                        type(actual["@id"]) is type(entry["raw_id"])
                        and actual["@id"] == entry["raw_id"]
                        and entry["doi_indices"] == doi_indices[entry["pointer"]]
                        and entry["pmids"] == expected_pmids(actual, entry["pointer"]),
                        "Wrong reference ID, DOI index set, or exact typed PMID observations",
                    )


def control(old, row, raw):
    e = old["identity_evidence"]
    (node,) = row["release_nodes"]
    (producer,) = row["producer"]
    require(
        (
            row["ordinal"],
            row["occurrence_id"],
            row["release_row_sha256"],
            producer["ordinal"],
            producer["sha256"],
            node["ordinal"],
            node["sha256"],
            row["raw_record_indices"],
            row["bacdive_id"],
            row["target"],
        )
        == (
            old["release_row"],
            old["occurrence_id"],
            old["release_row_sha256"],
            old["producer_row"],
            old["producer_row_sha256"],
            old["release_node_row"],
            old["node_row_sha256"],
            [old["record_index"]],
            old["bacdive_id"],
            str(old["object_taxon_id"]),
        ),
        "Control occurrence, producer, release-node or strain mismatch",
    )
    (numeric,) = raw["numeric"]
    (owner,) = raw["classification"]
    (link,) = owner["links"]
    (entry,) = link["entries"]
    require(
        (
            numeric["id_pointer"],
            numeric["level"],
            numeric["links"],
            owner["species_pointer"],
            link["raw_id"],
            link["pointer"],
            entry["pointer"],
            digest(node["name"].encode()),
        )
        == (
            e["uncited_numeric_field"],
            e["matching_level"],
            [],
            e["species_field"],
            e["raw_reference_id"],
            e["reference_pointer"],
            e["reference_entry"]["reference_pointer"],
            e["released_species_label_sha256"],
        ),
        "Wrong control numeric or name reference",
    )
    require(
        row["name_owner_identifiers"]
        == {"doi": ["10.1099/ijsem.0.001411"], "registry_doi": [], "pmid": ["27958192"]}
        and not any(row["numeric_owner_identifiers"].values()),
        "Different control paper roles",
    )
    inventory = [[p["role"], p["pointer"], p["doi"]] for p in raw["record_doi_inventory"]]
    require(
        inventory == old["record_doi_inventory_independent_of_edge"],
        "Changed control record bibliography",
    )


def reopen_members(kg, producer_map, node_map, producer_pin, node_pin):
    actual_producer, actual_nodes = defaultdict(list), defaultdict(list)
    for filename, pin, mode in [
        (kg / "data/transformed/bacdive/edges.tsv", producer_pin, "producer"),
        (kg / "data/merged/20260929/merged-kg_nodes.tsv", node_pin, "node"),
    ]:
        with filename.open("rb") as source:
            sha = hashlib.sha256(source.readline())
            for ordinal, line in enumerate(source, 1):
                sha.update(line)
                if (
                    mode == "producer"
                    and line.startswith(b"kgmicrobe.strain:")
                    and b"\tNCBITaxon:" in line
                ):
                    key = digest(line.rstrip(b"\r\n"))
                    if key in producer_map:
                        actual_producer[key].append(dict(ordinal=ordinal, sha256=digest(line)))
                elif mode == "node" and line.startswith(b"NCBITaxon:"):
                    curie, category, name, *_ = line.split(b"\t", 3)
                    if curie in node_map:
                        actual_nodes[curie].append(
                            dict(
                                ordinal=ordinal,
                                sha256=digest(line),
                                category=category.decode(),
                                name=name.decode(),
                            )
                        )
            require(sha.hexdigest() == pin, "Member differs from authority")
    require(
        all(actual_producer[k] == v for k, v in producer_map.items()),
        "Producer projection matches differ",
    )
    require(all(actual_nodes[k] == v for k, v in node_map.items()), "Release node matches differ")


def verify_disposition(row, cells, bid, raw_indices, raw):
    nodes = row["release_nodes"]
    good_node = (
        len(nodes) == 1 and nodes[0]["category"] == "biolink:OrganismTaxon" and nodes[0]["name"]
    )
    numeric = (
        []
        if raw is None
        else [
            i
            for i, v in enumerate(raw["numeric"])
            if type(v["id"]) in (int, str) and str(v["id"]) == cells[2].decode().split(":")[1]
        ]
    )
    names = (
        []
        if raw is None or not good_node
        else [i for i, o in enumerate(raw["classification"]) if o["species"] == nodes[0]["name"]]
    )
    require(
        (numeric, names, [raw["numeric"][i]["level"] for i in numeric])
        == (row["matching_numeric_indices"], row["exact_species_indices"], row["numeric_levels"]),
        "Changed occurrence field correspondence",
    )
    if bid is None:
        expected = "subject_without_direct_bacdive_id"
    elif cells[4] != b"infores:bacdive":
        expected = "not_bacdive_primary_source"
    elif cells[1] != b"biolink:subclass_of" or cells[3] != b"rdfs:subClassOf":
        expected = "noncanonical_predicate_or_relation"
    elif len(row["producer"]) != 1:
        expected = "producer_ambiguous" if row["producer"] else "producer_missing"
    elif len(raw_indices) != 1:
        expected = "raw_ambiguous" if raw_indices else "raw_missing"
    elif len(numeric) != 1:
        expected = "numeric_ambiguous" if numeric else "numeric_no_match"
    elif len(nodes) != 1:
        expected = "release_node_ambiguous" if nodes else "release_node_missing"
    elif nodes[0]["category"] != "biolink:OrganismTaxon":
        expected = "release_node_wrong_category"
    elif len(names) != 1:
        expected = "name_ambiguous" if names else "name_no_exact_match"
    else:
        expected = "exact_numeric_and_taxon_name"
    require(row["disposition"] == expected, "Saved occurrence disposition differs")
    return expected


def verify(kg, private, output):
    summary_bytes = (output / "summary.json").read_bytes()
    r = json.loads(summary_bytes)
    release = json.loads(checked(kg / "data/merged/20260929/manifest.json", RELEASE))
    final = json.loads(checked(kg / "data/transformed/bacdive/source_finalization.json", FINALIZER))
    edge_sha = release["members"][MEMBER]["sha256"]
    require(
        (
            r["release_manifest_sha256"],
            r["selected_scope_sha256"],
            r["raw_sha256"],
            r["catalog_sha256"],
            r["catalog_readback_sha256"],
            r["producer_fingerprint_sha256"],
            r["producer_finalization_sha256"],
            r["producer_edge_sha256"],
            r["release_edge_sha256"],
            r["release_node_sha256"],
        )
        == (
            RELEASE,
            SCOPE,
            RAW_SHA,
            CATALOG,
            VERIFIER,
            FINGERPRINT,
            FINALIZER,
            final["members"]["edges.tsv"]["sha256"],
            edge_sha,
            release["members"]["merged-kg_nodes.tsv"]["sha256"],
        ),
        "Unbound source",
    )
    require((r["phase"], r["ordinal"]) in (("canary", CONTROL), ("full", None)), "Invalid phase")
    require(
        r["scientific_review_credit"] == r["production_credit"] == 0
        and r["generating_raw_version_certified"] is False,
        "Changed scope",
    )
    old = json.loads(checked(private / "bacdive-taxonomic-classification-owner-3451221.json", OLD))
    rows = iter(items(checked(output / "occurrences.jsonl.gz", r["occurrence_stream_sha256"])))
    raw_stream = items(checked(output / "raw-taxonomy.jsonl.gz", r["raw_projection_stream_sha256"]))
    sources = {}
    for saved in raw_stream:
        require(saved["record_index"] not in sources, "Repeated retained record")
        sources[saved["record_index"]] = saved
    seen = set()
    index_by_bid = defaultdict(list)
    with verified_catalog(private / "doi-full.sqlite", CATALOG) as db:
        for i, raw in iter_records(kg / "data/raw/bacdive_strains.json"):
            index_by_bid[raw["General"]["BacDive-ID"]].append(i)
            if i in sources:
                source_replay(raw, sources[i], db)
                seen.add(i)
    require(
        seen == set(sources) and len(seen) == r["retained_source_records"], "Missing raw source"
    )
    mask = masks(private / "selected-review-scope-v1", edge_sha)
    states, level, fields, distinct = Counter(), Counter(), Counter(), defaultdict(set)
    name_references, eligible, excluded, pilot_seen = Counter(), 0, 0, False
    producer_map, node_map = {}, {}
    name_identifier_combinations, context, multiplicity = Counter(), Counter(), Counter()
    with (kg / "data/transformed/bacdive/edges.tsv").open("rb") as producer_file:
        producer_header = producer_file.readline().rstrip(b"\r\n").split(b"\t")
    with (kg / "data/merged/20260929" / MEMBER).open("rb") as stream:
        header = stream.readline()
        h = hashlib.sha256(header)
        release_header = header.rstrip(b"\r\n").split(b"\t")
        positions = [release_header.index(field) for field in producer_header]
        for ordinal, line in enumerate(stream, 1):
            h.update(line)
            if r["ordinal"] is not None and ordinal != r["ordinal"]:
                continue
            if not line.startswith(b"kgmicrobe.strain:"):
                continue
            cells = line.split(b"\t", 5)
            if not (
                cells[0].startswith(b"kgmicrobe.strain:")
                and re.fullmatch(rb"NCBITaxon:[1-9][0-9]*", cells[2])
            ):
                continue
            if not is_eligible(mask, ordinal):
                excluded += 1
                continue
            eligible += 1
            row = next(rows)
            row_sha = digest(line)
            oid = occurrence_id(
                manifest_sha256=RELEASE,
                member=MEMBER,
                member_sha256=edge_sha,
                row_number=ordinal,
                row_sha256=row_sha,
            )
            require(
                (ordinal, oid, row_sha, cells[2].decode().split(":")[1])
                == (row["ordinal"], row["occurrence_id"], row["release_row_sha256"], row["target"]),
                "Wrong occurrence",
            )
            ids = row["raw_record_indices"]
            direct = re.fullmatch(rb"kgmicrobe\.strain:bacdive_([1-9][0-9]*)", cells[0])
            bid = int(direct[1]) if direct else None
            require(
                row["bacdive_id"] == bid and ids == index_by_bid.get(bid, []),
                "Wrong release strain membership",
            )
            require(
                [row[k] for k in ("predicate", "relation", "source")]
                == [cells[k].decode() for k in (1, 3, 4)],
                "Wrong release predicate, relation or primary source",
            )
            all_cells = line.rstrip(b"\r\n").split(b"\t")
            projection = digest(b"\t".join(all_cells[k] for k in positions))
            require(
                row["producer_projection_sha256"] == projection
                and producer_map.setdefault(projection, row["producer"]) == row["producer"],
                "Wrong release projection",
            )
            require(
                node_map.setdefault(cells[2], row["release_nodes"]) == row["release_nodes"],
                "Inconsistent released target",
            )
            raw = sources[ids[0]] if len(ids) == 1 else None
            bound = (
                raw is not None
                and len(row["producer"]) == 1
                and [cells[0].decode(), cells[1], cells[3], cells[4]]
                == [
                    f"kgmicrobe.strain:bacdive_{raw['bacdive_id']}",
                    b"biolink:subclass_of",
                    b"rdfs:subClassOf",
                    b"infores:bacdive",
                ]
            )
            require(
                bound == row["release_producer_raw_bound"],
                "Wrong eligibility for field correspondence",
            )
            states[verify_disposition(row, cells, bid, ids, raw)] += 1
            if bound:
                ns = [
                    v
                    for v in raw["numeric"]
                    if type(v["id"]) in (str, int) and str(v["id"]) == row["target"]
                ]
                node = row["release_nodes"]
                owners = [
                    o
                    for o in raw["classification"]
                    if len(node) == 1
                    and node[0]["category"] == "biolink:OrganismTaxon"
                    and node[0]["name"]
                    and o["species"] == node[0]["name"]
                ]
                if len(ns) == 1:
                    level[str(ns[0]["level"])] += 1
                multiplicity[f"numeric_{min(len(ns), 2)}_name_{min(len(owners), 2)}"] += 1
                for role in {v["role"] for v in raw["record_doi_inventory"]}:
                    context[role] += 1
                if any(v["doi"] == REGISTRY for v in raw["record_doi_inventory"]):
                    context["registry_anywhere"] += 1
                if len(owners) == 1:
                    for resolution in {link["resolution"] for link in owners[0]["links"]} or {
                        "no_owner_ref"
                    }:
                        name_references[resolution] += 1
                for key, group in [
                    ("numeric_owner_identifiers", ns),
                    ("name_owner_identifiers", owners),
                ]:
                    ids = identifiers(group if len(group) == 1 else [], raw["record_doi_inventory"])
                    require(ids == row[key], "Reported DOI/PMID owner differs")
                    if key == "name_owner_identifiers" and (ids["doi"] or ids["pmid"]):
                        state = "exact_numeric" if len(ns) == 1 else "without_unique_numeric"
                        codes = (
                            "both"
                            if ids["doi"] and ids["pmid"]
                            else "doi_only"
                            if ids["doi"]
                            else "pmid_only"
                        )
                        name_identifier_combinations[state + "." + codes] += 1
                    for kind, vals in ids.items():
                        if vals:
                            fields[key + "." + kind] += 1
                            distinct[key + "." + kind].update(vals)
            else:
                require(
                    not any(row["name_owner_identifiers"].values())
                    and not any(row["numeric_owner_identifiers"].values()),
                    "Unbound occurrence received linked identifiers",
                )
            if ordinal == CONTROL:
                control(old, row, raw)
                pilot_seen = True
        require(h.hexdigest() == edge_sha and next(rows, None) is None, "Changed source population")
    require(
        (
            eligible,
            excluded,
            dict(states),
            dict(level),
            dict(fields),
            {k: len(v) for k, v in distinct.items()},
        )
        == (
            r["eligible"],
            r["excluded"],
            r["dispositions"],
            r["unique_numeric_matching_levels"],
            r["qualified_identifier_occurrences"],
            r["qualified_distinct_identifiers"],
        ),
        "Published counters differ",
    )
    reopen_members(kg, producer_map, node_map, r["producer_edge_sha256"], r["release_node_sha256"])
    require(
        dict(context) == r["source_bound_occurrences_by_context_doi_role"]
        and dict(multiplicity) == r["joint_field_multiplicities_capped_at_two"],
        "Wrong record context or taxonomic field multiplicities",
    )
    require(pilot_seen, "Original control absent")
    return dict(
        phase=r["phase"],
        verified=True,
        summary_sha256=digest(summary_bytes),
        original_control_sha256=OLD,
        eligible=eligible,
        excluded=excluded,
        source_records=len(sources),
        qualified_name_owner_reference_resolutions=dict(name_references),
        name_publication_identifier_combinations=dict(name_identifier_combinations),
        qualified_identifier_occurrences=dict(fields),
        scientific_review_credit=0,
        production_credit=0,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["kg", "private", "out", "receipt"]:
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    data = encoded(verify(args.kg, args.private, args.out))
    save_once(args.receipt, data)
    checked(args.receipt, digest(data))
    print(digest(data))
