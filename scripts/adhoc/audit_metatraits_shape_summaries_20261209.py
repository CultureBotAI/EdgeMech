"""Match generic released cell shape literals to retained NCBI summaries for #333.

2026-12-09. Read the frozen release, selected scope, finalized MetaTraits output
and three local JSONL files. Save aggregate counts or a value-free single-row
locator. This is a morphology-only preparation tool, with no scientific credit.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path
import tarfile
import zlib

from prepare_bacdive_citation_20261208 import digest, encoded, save_once


RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
FINAL = "ab8c2fd8a1e032410b9c741c1b9ba4a63569cabf6d250935cc1de567306809a0"
FINGERPRINT = "4dac062965e49efd870953f2073c6ca3c3c7e8a60e7eff944a822dba51a0eb19"
TAXDUMP = "2e9675bdb2c353aae185316319c23c06955eec1bbf9efed4e39875661ee8d2d1"
RAW = {
    "species": "1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7",
    "genus": "a609b888016542af083ac1f4abe354f275dea8a75d97527a44daf8aa30634267",
    "family": "b89e23bae432b308dffc3ef0c4ae86db438f106b48dae4508e771c22fc70a511",
}
FILTER = {"primary_knowledge_source": b"infores:metatraits", "predicate": b"biolink:has_phenotype",
          "object": b"METPO:1000666", "has_percentage": b"0.0"}
DISPOSITIONS = (
    "missing_release_node_or_label", "ambiguous_release_node_or_label", "missing_species_record",
    "ambiguous_species_record", "missing_shape_summary", "ambiguous_shape_summary",
    "positive_categorical_without_boolean", "boolean_key_present", "other_shape_summary",
)


def require(value, message):
    if not value:
        raise ValueError(message)


def checked(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, "Pinned input changed")
    return data


def lines(path, expected):
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for line in source:
            checksum.update(line)
            yield line
    require(checksum.hexdigest() == expected, "Scanned file digest differs")


def classify(summaries):
    shapes = [(i, item) for i, item in enumerate(summaries) if item["name"] == "cell shape"]
    if not shapes:
        return "missing_shape_summary", None
    if len(shapes) != 1:
        return "ambiguous_shape_summary", None
    index, shape = shapes[0]
    percentages = shape.get("percentages")
    if not isinstance(percentages, dict) or not percentages:
        return "other_shape_summary", index
    if any(label.strip().casefold() in {"true", "false"} for label in percentages):
        return "boolean_key_present", index
    values = list(percentages.values())
    positive = (shape.get("is_discrete") is True and type(shape.get("num_observations")) is int
                and shape["num_observations"] > 0 and all(label.strip() for label in percentages)
                and all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 100 for v in values)
                and max(values) > 0)
    return ("positive_categorical_without_boolean" if positive else "other_shape_summary"), index


@dataclass(frozen=True)
class Edge:
    ordinal: int
    subject: bytes
    relation: bytes
    row_sha256: str


def edges(path, sha, ordinal=None):
    rows = lines(path, sha)
    header = next(rows).rstrip(b"\r\n").decode().split("\t")
    filters = [(header.index(name), val) for name, val in FILTER.items()]
    subject, relation = (header.index(k) for k in ("subject", "relation"))
    selected = []
    for i, raw in enumerate(rows, 1):
        if (ordinal is not None and i != ordinal) or FILTER["object"] not in raw:
            continue
        fields = raw.rstrip(b"\r\n").split(b"\t")
        require(len(fields) == len(header), "Unexpected edge column count")
        if all(fields[j] == val for j, val in filters):
            selected.append(Edge(i, fields[subject], fields[relation], digest(raw)))
    return selected


def check_scope(scope_dir, scope, targets):
    pending = {e.ordinal for e in targets}
    for part in scope["partitions"]:
        selected = [i for i in range(part["first"], part["last"] + 1) if i in pending]
        if not selected:
            continue
        mask = zlib.decompress(checked(scope_dir / part["file"], part["sha256"]))
        require(digest(mask) == part["bitmap_sha256"], "Eligibility bitmap differs")
        for i in selected:
            offset = i - part["first"]
            require(mask[offset // 8] & 1 << (offset % 8), "Shape target outside selected population")
        pending.difference_update(selected)
    require(not pending, "Shape target missing from scope")


def node_names(path, sha, ids, labels=()):
    rows = lines(path, sha)
    header = next(rows).rstrip(b"\r\n").decode().split("\t")
    require(header[:3] == ["id", "category", "name"], "Unexpected node schema")
    by_id, by_label = defaultdict(list), defaultdict(set)
    for i, raw in enumerate(rows, 1):
        key, _, name, _ = raw.split(b"\t", 3)
        if key in ids:
            by_id[key].append((name, i, digest(raw)))
        if name in labels:
            by_label[name].add(key)
    return by_id, by_label


def taxdump(path, labels, ids):
    """Use rank and exact scientific names from this producer's pinned archive."""
    names, scientific, ranks = defaultdict(set), defaultdict(set), {}
    with tarfile.open(fileobj=io.BytesIO(checked(path, TAXDUMP)), mode="r:gz") as archive:
        require(all(archive.getnames().count(k) == 1 for k in ("names.dmp", "nodes.dmp")),
                "Taxdump members missing or repeated")
        with archive.extractfile("names.dmp") as stream:
            for raw in stream:
                tid, name, _, kind = raw.rstrip(b"\r\n").removesuffix(b"\t|").split(b"\t|\t")
                if name not in labels:
                    continue
                key = b"NCBITaxon:" + tid
                names[name].add(key)
                if kind == b"scientific name":
                    scientific[name].add(key)
        relevant = set(ids)
        for keys in names.values():
            relevant.update(keys)
        with archive.extractfile("nodes.dmp") as stream:
            for raw in stream:
                tid, _, rank, _ = raw.split(b"\t|\t", 3)
                key = b"NCBITaxon:" + tid
                if key in relevant:
                    require(key not in ranks, "Repeated taxdump rank")
                    ranks[key] = rank
    return names, scientific, ranks


def identity_route(subject, name, release_ids, producer_ids, nodes_agree, unique_edge, names, scientific, ranks):
    if not name:
        return "missing"
    competing = names | {key for key in release_ids if key.startswith(b"NCBITaxon:")}
    if any(ranks.get(key) in {b"species", None} for key in competing - {subject}):
        return "ambiguous"
    if producer_ids - {subject}:
        return "ambiguous"
    if release_ids == {subject}:
        return "globally_unique"
    if not (nodes_agree and unique_edge and producer_ids == {subject}
            and ranks.get(subject) == b"species" and subject in scientific):
        return "ambiguous"
    return "species_producer_disambiguated"


def summaries(path, sha, labels):
    matched = defaultdict(list)
    total, with_id = 0, 0
    for total, raw in enumerate(lines(path, sha), 1):
        record = json.loads(raw)
        name = record["tax_name"].encode("utf-8")
        with_id += any(record.get(k) is not None for k in ("tax_id", "taxid", "ncbi_tax_id"))
        if name in labels:
            disposition, index = classify(record["summaries"])
            matched[name].append((disposition, total, digest(raw), index))
    return matched, {"records": total, "records_with_explicit_tax_id_field": with_id}


def retained_summaries(raw_dir, labels, pins):
    by_rank, inventory = {}, {}
    for rank, sha in pins.items():
        path = raw_dir / f"ncbi_{rank}_summary.jsonl.gz"
        by_rank[rank], inventory[rank] = summaries(path, sha, labels)
    return by_rank, inventory


def associate(kg, scope_dir, ordinal):
    folder = kg / "data/merged/20260929"
    producer = kg / "data/transformed/metatraits"
    release = json.loads(checked(folder / "manifest.json", RELEASE))
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", SCOPE))
    final = json.loads(checked(producer / "source_finalization.json", FINAL))
    fp = json.loads(checked(producer / "source_fingerprint.json", FINGERPRINT))
    for item in release["provenance"]["configured_source_markers"]["metatraits"].split():
        key, prefix = item.split("=")
        val = fp["schema"]["digest"] if key == "schema" else fp[key]
        require(val.startswith(prefix), "Release source fingerprint differs")
    require(final["producer_code"]["fingerprint"] == fp["code"], "Finalized code marker differs")
    members = release["members"]
    edge_pin = members["merged-kg_edges.tsv"]["sha256"]
    node_pin = members["merged-kg_nodes.tsv"]["sha256"]
    require(scope["release_manifest_sha256"] == RELEASE and scope["edge_member_sha256"] == edge_pin,
            "Selected scope differs from release")
    targets = edges(folder / "merged-kg_edges.tsv", edge_pin, ordinal)
    require(len(targets) == (10601 if ordinal is None else 1), "Released selection differs")
    check_scope(scope_dir, scope, targets)
    ids = {target.subject for target in targets}
    release_nodes, _ = node_names(folder / "merged-kg_nodes.tsv", node_pin, ids)
    labels = {row[0] for rows in release_nodes.values() for row in rows if row[0]}
    _, same_label = node_names(folder / "merged-kg_nodes.tsv", node_pin, set(), labels)
    finalized = final["members"]
    source_nodes, producer_labels = node_names(producer / "nodes.tsv", finalized["nodes.tsv"]["sha256"], ids, labels)
    source_edges = defaultdict(list)
    for row in edges(producer / "edges.tsv", finalized["edges.tsv"]["sha256"]):
        if row.subject in ids:
            source_edges[row.subject, row.relation].append(row)
    raw_dir = kg / "data/raw"
    require([row["sha256"] for row in final["inputs"] if Path(row["path"]).name == "taxdump.tar.gz"] == [TAXDUMP],
            "Rank archive differs from an actual producer input")
    tax_ids = {key for keys in same_label.values() for key in keys}
    names, scientific, tax_ranks = taxdump(raw_dir / "taxdump.tar.gz", labels, tax_ids)
    ranks, inventory = retained_summaries(raw_dir, labels, RAW)
    counts = Counter({key: 0 for key in DISPOSITIONS})
    producer_nodes = Counter()
    producer_edges = Counter()
    identity_counts, positive_by_route, positive_producer_edges, global_identity_counts = Counter(), Counter(), Counter(), Counter()
    rank_counts, missing_species_overlap = Counter(), Counter()
    positive_identity_detail, unresolved_identity_detail = Counter(), Counter()
    rank_overlaps = {rank: Counter() for rank in RAW}
    witnesses = hashlib.sha256()
    for edge in targets:
        nodes = release_nodes.get(edge.subject, [])
        name = nodes[0][0] if len(nodes) == 1 else b""
        match = ranks["species"].get(name, [])
        candidates = source_edges.get((edge.subject, edge.relation), [])
        pnodes = source_nodes.get(edge.subject, [])
        stable_node = len(pnodes) == 1 and name and pnodes[0][0] == name
        route = identity_route(edge.subject, name, same_label[name], producer_labels[name], stable_node,
                               len(candidates) == 1, names[name], scientific[name], tax_ranks)
        identity_counts[route] += 1
        alternatives = same_label[name] - {edge.subject}
        namespace = edge.subject.split(b":", 1)[0]
        inside = any(key.split(b":", 1)[0] == namespace for key in alternatives)
        global_status = ("unavailable" if not name else "same_namespace_collision" if inside else
                         "other_namespace_collision" if alternatives else "unique")
        global_identity_counts[global_status] += 1
        rank = tax_ranks.get(edge.subject)
        rank_status = "species" if rank == b"species" else "unavailable" if rank is None else "other_rank"
        rank_counts[rank_status] += 1
        if len(nodes) > 1 or route == "ambiguous":
            status = "ambiguous_release_node_or_label"
        elif not name:
            status = "missing_release_node_or_label"
        elif len(match) != 1:
            status = "ambiguous_species_record" if match else "missing_species_record"
        else:
            status = match[0][0]
        counts[status] += 1
        for rank in RAW:
            n = len(ranks[rank].get(name, []))
            rank_overlaps[rank]["no_label_match" if n == 0 else "unique_label" if n == 1 else "multiple_records"] += 1
        edge_status = "unique" if len(candidates) == 1 else "multiple" if candidates else "absent"
        producer_edges[edge_status] += 1
        if status == "positive_categorical_without_boolean":
            positive_by_route[route] += 1
            positive_producer_edges[edge_status] += 1
        pstatus = ("no_node" if not pnodes else "multiple_nodes" if len(pnodes) > 1 else
                   "same_id_and_label" if name and pnodes[0][0] == name else "same_id_different_label")
        producer_nodes[pstatus] += 1
        sci_match = "exact_scientific_name" if edge.subject in scientific[name] else "no_exact_scientific_name"
        if status == "positive_categorical_without_boolean":
            positive_identity_detail["/".join((route, rank_status, pstatus, sci_match))] += 1
        if route == "ambiguous":
            unresolved_identity_detail["/".join((rank_status, pstatus, "species_record" if match else "missing_species_record"))] += 1
        if not match:
            alternate = [k for k in ("genus", "family") if ranks[k].get(name)]
            missing_species_overlap["/".join(alternate) if alternate else "neither"] += 1
        evidence = {
            "release_ordinal": edge.ordinal, "release_row_sha256": edge.row_sha256, "disposition": status,
            "identity_route": route, "global_label_scope": global_status,
            "release_node": {"row": nodes[0][1], "sha256": nodes[0][2]} if len(nodes) == 1 else None,
            "producer_node": {"row": pnodes[0][1], "sha256": pnodes[0][2]} if len(pnodes) == 1 else None,
            "producer_edge": {"row": candidates[0].ordinal, "sha256": candidates[0].row_sha256}
                             if len(candidates) == 1 else None,
            "species_summary": {"line": match[0][1], "sha256": match[0][2], "shape_index": match[0][3]}
                               if len(match) == 1 and route in {"globally_unique", "species_producer_disambiguated"} else None,
        }
        witnesses.update(encoded(evidence))
    require(sum(counts.values()) == len(targets), "Incomplete disposition count")
    return {
        "schema": "edgemech-morphology-source-association/1", "phase": "full" if ordinal is None else "single",
        "input_sha256": {"release_manifest": RELEASE, "scope": SCOPE, "release_edges": edge_pin,
                         "release_nodes": node_pin, "source_finalization": FINAL, "source_fingerprint": FINGERPRINT,
                         "producer_edges": finalized["edges.tsv"]["sha256"], "producer_nodes": finalized["nodes.tsv"]["sha256"],
                         "retained_rank_files": RAW, "producer_taxdump": TAXDUMP},
        "occurrences": len(targets), "distinct_target_subjects": len(ids), "dispositions": dict(counts),
        "producer_edge_matches": dict(producer_edges), "producer_node_matches": dict(producer_nodes),
        "identity_routes": dict(identity_counts), "global_release_label_scope": dict(global_identity_counts),
        "target_taxdump_ranks": dict(rank_counts), "positive_by_identity_route": dict(positive_by_route),
        "positive_by_producer_edge": dict(positive_producer_edges),
        "positive_by_route_rank_producer_label_scientific_name": dict(positive_identity_detail),
        "ambiguous_by_rank_producer_label_raw_presence": dict(unresolved_identity_detail),
        "missing_species_spelling_by_other_rank_overlap": dict(missing_species_overlap),
        "rank_file_inventory": inventory, "exact_label_overlap_by_rank": rank_overlaps,
        "occurrence_locator_digest": witnesses.hexdigest(), "single_occurrence_locator": evidence if ordinal is not None else None,
        "raw_generating_version_proved": False, "scientific_review_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "scope", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--ordinal", type=int)
    select.add_argument("--full", action="store_true")
    args = parser.parse_args()
    data = encoded(associate(args.kg, args.scope, args.ordinal))
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    main()
