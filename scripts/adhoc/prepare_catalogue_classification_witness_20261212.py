"""Project one September release row, producer row, endpoints and immediate catalogue source.

EdgeMech catalogue provenance, 2026-12-12. Takes the sealed one-original physical
pilot and local retained KG-Microbe checkout. Outputs only the neutral source files.
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from check_residual_bacdive_record_versions_20261211 import EDGES, pinned
from count_catalogue_classification_owners_20261211 import (
    COHORT,
    PREFIX,
    PRODUCER,
    mapping_inputs,
    owner_evidence,
)
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

PILOT = "da62928dbefea8e55e60d2080048fb12360ac2995f637f49b6c4b30e33ebf08d"
NODES = "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5"
FINALIZATION = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"


def select_lines(path, checksum, select):
    signature = sha256()
    matches = []
    with path.open("rb") as stream:
        head = next(stream)
        signature.update(head)
        for line_no, raw in enumerate(stream, 2):
            signature.update(raw)
            if select(line_no, raw):
                matches.append((line_no, raw))
    require(signature.hexdigest() == checksum, f"Changed member: {path.name}")
    return head, matches


def fields(head, line):
    return dict(zip(head.rstrip(b"\n").split(b"\t"), line.rstrip(b"\n").split(b"\t"), strict=True))


def native_item(index, record):
    status, positions, roles = owner_evidence(record, index)
    require(
        status == "unique_source_field" and roles == ["catalogue_url"],
        "Expected one field with a catalogue source",
    )
    field, pointer, numbered = positions
    ref_path, ref_id = numbered
    reference = record["Reference"][int(ref_path.rsplit("/", 1)[1])]
    risk = record["Safety information"]["risk assessment"]
    require(
        reference["@id"] == risk["@ref"] == ref_id and type(ref_id) is int,
        "Different native reference",
    )
    base = f"/{index}"
    risk_path = base + "/Safety information/risk assessment"
    require(
        field == risk_path + "/biosafety level" and pointer == risk_path + "/@ref",
        "Different owner path",
    )
    deposits = record["External links"]["culture collection no."]
    url = reference["doi/url"]
    require(
        not reference.get("pubmed")
        and url.rsplit("/", 1)[1].replace("-", " ") in deposits.split(", "),
        "Reference does not identify the strain deposit",
    )
    locality = record["Isolation, sampling and environmental information"]["isolation"]
    require(
        locality["@ref"] == ref_id and locality["sample type"] == "hot spring",
        "Different locality or source",
    )
    return {
        "raw_member_sha256": RAW_SHA,
        "record_index": index,
        "fields": {
            base + "/General/BacDive-ID": record["General"]["BacDive-ID"],
            base + "/Name and taxonomic classification/species": record[
                "Name and taxonomic classification"
            ]["species"],
            base + "/External links/culture collection no.": deposits,
            base
            + "/Isolation, sampling and environmental information/isolation/sample type": locality[
                "sample type"
            ],
            base + "/Isolation, sampling and environmental information/isolation/@ref": locality[
                "@ref"
            ],
            field: risk["biosafety level"],
            pointer: risk["@ref"],
            ref_path: {key: reference[key] for key in ("@id", "authors", "catalogue", "doi/url")},
        },
    }


def prepare(repo, pilot, out):
    (control,) = json.loads(pinned(pilot, PILOT))["rows"]
    require(
        control["eligible"] is True
        and all(
            control[k] is False
            for k in ("frozen_overlap", "historical_overlap", "already_observed")
        ),
        "Physical pilot status",
    )
    mapping_inputs(repo)
    release = repo / "data/merged/20260929"
    line_number = control["ordinal"] + 1
    head, matches = select_lines(
        release / "merged-kg_edges.tsv", EDGES, lambda n, _: n == line_number
    )
    ((_, line),) = matches
    row = fields(head, line)
    require(
        digest(line) == control["row_sha256"]
        and tuple(
            row[k] for k in (b"predicate", b"object", b"relation", b"primary_knowledge_source")
        )
        == COHORT,
        "Different released identity",
    )
    subject = row[b"subject"]
    require(subject.startswith(PREFIX), "Unexpected subject")
    record_id = int(subject[len(PREFIX) :])
    require(
        row[b"publications"] == f"https://bacdive.dsmz.de/strain/{record_id}".encode(),
        "Different record URL",
    )
    source = repo / "data/transformed/bacdive"
    fin = json.loads(pinned(source / "source_finalization.json", FINALIZATION))
    require(fin["members"]["edges.tsv"]["sha256"] == PRODUCER, "Unbound producer")
    with (source / "edges.tsv").open("rb") as stream:
        expected_head = next(stream)
    expected = b"\t".join(row[k] for k in expected_head.rstrip(b"\n").split(b"\t")) + b"\n"
    ph, producer = select_lines(source / "edges.tsv", PRODUCER, lambda _, raw: raw == expected)
    ((producer_line, producer_row),) = producer
    require(ph == expected_head, "Producer header changed")
    ids = {subject, row[b"object"]}
    nh, endpoints = select_lines(
        release / "merged-kg_nodes.tsv", NODES, lambda _, raw: raw.partition(b"\t")[0] in ids
    )
    require(
        len(endpoints) == 2 and {raw.partition(b"\t")[0] for _, raw in endpoints} == ids,
        "Endpoint multiplicity",
    )
    nodes = []
    for n, raw in endpoints:
        node = fields(nh, raw)
        nodes.append(
            {
                "physical_line": n,
                "row_sha256": digest(raw),
                **{k: node[k.encode()].decode() for k in ("id", "category", "name")},
            }
        )
    (native,) = [
        native_item(i, r)
        for i, r in iter_records(repo / "data/raw/bacdive_strains.json")
        if r["General"]["BacDive-ID"] == record_id
    ]
    source_ids = {
        "ordinal": control["ordinal"],
        "occurrence_id": control["occurrence_id"],
        "release_physical_line": line_number,
        "release_row_sha256": digest(line),
        "producer_physical_line": producer_line,
        "producer_row_sha256": digest(producer_row),
        "producer_member_sha256": PRODUCER,
        "producer_finalization_sha256": FINALIZATION,
        "release_edge_member_sha256": EDGES,
        "release_node_member_sha256": NODES,
    }
    for name, data in {
        "RELEASE.tsv": head + line,
        "PRODUCER.tsv": ph + producer_row,
        "ENDPOINTS.json": encoded(nodes),
        "NATIVE.json": encoded(native),
        "SOURCE-POSITIONS.json": encoded(source_ids),
    }.items():
        save_once(out / name, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("repo", "pilot", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    prepare(args.repo, args.pilot, args.out)
