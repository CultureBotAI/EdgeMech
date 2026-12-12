"""Reopen one BacDive release occurrence and its field-owned numbered reference.

For EdgeMech #321, 2026-12-12. Run pilot then packet with --root (study),
--repo (retained KG-Microbe), and --out (private). The physical pilot must exist
at operator/physical-pilot.json. Outputs are source metadata only.
"""

import argparse
import gzip
import json
from pathlib import Path

from prepare_catalogue_classification_witness_20261212 import (
    EDGES,
    FINALIZATION,
    NODES,
    PRODUCER,
    RAW_SHA,
    digest,
    encoded,
    fields,
    iter_records,
    pinned,
    require,
    save_once,
    select_lines,
)

ORDINAL = 6546623
PILOT = "53fd4da254e03c7ab455c8d2cb877a660ee9b487f8dc17d1ac15394ce7682530"
ROUTE = "bacdive-grouped-reference-routes-20261211/verified/2000029.jsonl.gz"
ROUTE_SHA = "05c31f9189a69e8d45ed6f1becd628fca3511597d236a1f6a9e735e436b27738"
PREDICATE = "METPO:2000029"
INDEX = 1878
PREFIX = f"/{INDEX}"
REFERENCE = f"{PREFIX}/Reference/2"


def source(root, repo, out):
    physical, = json.loads(pinned(out / "operator/physical-pilot.json", PILOT))["rows"]
    require(physical["ordinal"] == ORDINAL and physical["eligible"] is True
            and all(physical[k] is False for k in ("frozen_overlap", "historical_overlap", "already_observed")),
            "Original scope differs")
    rows = [json.loads(line) for line in gzip.decompress(pinned(root / ROUTE, ROUTE_SHA)).splitlines()]
    (record_map, mapped), = [(r, o) for r in rows for o in r["originals"] if o["ordinal"] == ORDINAL]
    require(record_map["record_index"] == INDEX and mapped["source_class"] == "unique_entry"
            and all(mapped[k] == physical[k] for k in ("ordinal", "row_sha256", "occurrence_id")),
            "Different mapped original or source class")
    candidate, = mapped["candidates"]
    require(candidate["source"] == "entry" and candidate["position"] == [1, 4, 3]
            and candidate["reference_bindings"] == [{"reference_id": "23330", "candidate_items": [REFERENCE]}],
            "Different native source position")
    native, = [r for i, r in iter_records(repo / "data/raw/bacdive_strains.json") if i == INDEX]
    general = native["General"]
    block = native["Physiology and metabolism"]
    group, entry, field = candidate["position"]
    label, entries = list(block.items())[group]
    owner = entries[entry]
    sign, observed = list(owner.items())[field]
    ref = native["Reference"][2]
    require(general["BacDive-ID"] == 1816 and label == "metabolite utilization"
            and sign == "utilization activity" and observed == "-" and owner["@ref"] == ref["@id"] == 23330
            and [r["@id"] for r in native["Reference"]].count(ref["@id"]) == 1
            and native["Safety information"]["risk assessment"]["biosafety level"] == "1",
            "Changed field, catalogue identity or reference ownership")
    doi = ref["doi/url"].lower()
    pmid = str(ref["pubmed"])
    item = record_map["citation_items"][REFERENCE]
    require(candidate["doi"] == [doi] and candidate["pmid"] == [pmid] and item["role"] == "reference_doi"
            and item["dois"] == [[REFERENCE + "/doi~1url", ref["doi/url"], doi]]
            and item["pmids"] == {REFERENCE + "/pubmed": [ref["pubmed"], pmid]},
            "Numbered DOI or PMID does not belong to this item")
    field_pointer = f"{PREFIX}/Physiology and metabolism/{label}/{entry}"
    native_data = {
        "native_member_sha256": RAW_SHA, "record_index": INDEX, "map_member_sha256": ROUTE_SHA,
        "pointers": {PREFIX + "/General/BacDive-ID": general["BacDive-ID"],
                     PREFIX + "/Name and taxonomic classification/species":
                         native["Name and taxonomic classification"]["species"],
                     field_pointer: {k: owner[k] for k in ("@ref", "Chebi-ID", sign, "kind of utilization tested")},
                     REFERENCE: {k: ref[k] for k in ("@id", "authors", "title", "journal", "doi/url", "pubmed")}},
    }
    return physical, mapped, owner, native_data


def prepare(root, repo, out, phase):
    physical, mapped, owner, native = source(root, repo, out)
    pilot = encoded({"ordinal": ORDINAL, "physical_pilot_sha256": PILOT, **native})
    pilot_path = out / "operator/provider-pilot.json"
    if phase == "pilot":
        save_once(pilot_path, pilot)
        require(pilot_path.read_bytes() == pilot, "Persisted provider pilot differs")
        return
    require(pilot_path.read_bytes() == pilot, "Verify the saved provider pilot before preparing the packet")
    release = repo / "data/merged/20260929"
    rh, ((rn, line),) = select_lines(release / "merged-kg_edges.tsv", EDGES, lambda n, _: n == ORDINAL + 1)
    row = fields(rh, line)
    subject = row[b"subject"].decode()
    target = "CHEBI:" + str(owner["Chebi-ID"])
    require(digest(line) == physical["row_sha256"] and row[b"primary_knowledge_source"] == b"infores:bacdive"
            and row[b"predicate"].decode() == PREDICATE and row[b"object"].decode() == target
            and row[b"relation"].decode() == mapped["producer_relation"] and subject == "kgmicrobe.strain:bacdive_1816"
            and row[b"publications"].decode().split("|") == [
                "doi:" + native["pointers"][REFERENCE]["doi/url"], "https://bacdive.dsmz.de/strain/1816"],
            "Released field coordinates differ")
    producer_dir = repo / "data/transformed/bacdive"
    fin = json.loads(pinned(producer_dir / "source_finalization.json", FINALIZATION))
    require(fin["members"]["edges.tsv"]["sha256"] == PRODUCER, "Producer admission differs")
    path = producer_dir / "edges.tsv"
    with path.open("rb") as stream:
        header = next(stream)
    expected = b"\t".join(row[k] for k in header.rstrip(b"\n").split(b"\t")) + b"\n"
    ph, ((pn, producer),) = select_lines(path, PRODUCER, lambda _, raw: raw == expected)
    require(ph == header and mapped["producer"] == [[pn - 1, digest(producer)]], "Projected producer differs")
    ids = {subject.encode(), target.encode()}
    nh, nodes = select_lines(release / "merged-kg_nodes.tsv", NODES, lambda _, raw: raw.partition(b"\t")[0] in ids)
    require(len(nodes) == 2 and {raw.partition(b"\t")[0] for _, raw in nodes} == ids, "Missing endpoint")
    endpoints = [{"physical_line": n, "row_sha256": digest(raw),
                  **{k: fields(nh, raw)[k.encode()].decode() for k in ("id", "name", "category")}}
                 for n, raw in nodes]
    source_ids = {"ordinal": ORDINAL, "occurrence_id": physical["occurrence_id"], "release_line": rn,
                  "release_row_sha256": digest(line), "release_member_sha256": EDGES, "producer_line": pn,
                  "producer_ordinal_after_header": pn - 1,
                  "producer_row_sha256": digest(producer), "producer_member_sha256": PRODUCER,
                  "producer_finalization_sha256": FINALIZATION, "node_member_sha256": NODES}
    for name, content in {"RELEASE.tsv": rh + line, "PRODUCER.tsv": ph + producer,
                          "ENDPOINTS.json": encoded(endpoints), "NATIVE.json": encoded(native),
                          "SOURCE-POSITIONS.json": encoded(source_ids)}.items():
        save_once(out / "neutral" / name, content)
        require((out / "neutral" / name).read_bytes() == content, "Persisted neutral member differs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("pilot", "packet"))
    for key in ("root", "repo", "out"):
        cli.add_argument("--" + key, type=Path, required=True)
    args = cli.parse_args()
    prepare(args.root, args.repo, args.out, args.phase)
