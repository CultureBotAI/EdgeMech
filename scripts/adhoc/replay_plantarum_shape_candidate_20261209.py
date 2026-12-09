"""Replay one September morphology field with the corrected KG-Microbe producer (#480, 2026-12-09).

Inputs are the frozen species JSONL, source taxonomy row, METPO and the pinned producer
checkout. The private output contains the one-field input, native TSVs and a readback.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
from itertools import islice
from pathlib import Path

KG_HEAD = "eea874265c1a08d02aa84ed55f61350b30eb4407"
RELEASE_MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
EDGE_HEADER = "38e530c8a3e72dfbc088628b1270528467df55f010bac09dce9c854155b6b844"
RELEASE_ROW = "83030d27e384dec17299e840571297dfcb6b29559d87f3294bf0deda94c26c92"
SOURCE = "1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7"
SOURCE_LINE = "862c791bdf9df53d8a5d78b129aaf1efa82835d5a0cb4da8a82dab820109be17"
NODE_HEADER = "0604cdfbcc9fdc122da6154ea79a7c434e12b501f91650f57297164edd2cd3d9"
NODE_LINE = "ca193c3c9ac1438ca3b0e8b79d2f6db3a6e54c94605b494dd147b384ef759082"
METPO = {
    "metpo.json": "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a",
    "metpo_sheet.tsv": "ec9700569bf5e83d39fe4c29f525c06d3c396adfad2ce0bf33072b8b1a1b1409",
    "metpo-properties.tsv": "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63",
}
TAXON = "NCBITaxon:1590"
NAME = "Lactiplantibacillus plantarum"
NATIVE_EDGES = "2b37dc258a50bc0a8873985ec9ec4b855f810c91e2754ac3d0d883895ae014b4"
NATIVE_NODES = "261f05ed03a37681b033f57ab6d09a378edf460183564eeff31b2cf0246e3fd3"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def native_rows(path, expected):
    snapshot = path.read_bytes()
    require(sha(snapshot) == expected, f"Different native producer output: {path.name}")
    with io.StringIO(snapshot.decode("utf-8"), newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def check_code(kg):
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=kg, text=True).strip()
    require(head == KG_HEAD, "Different KG-Microbe revision")
    subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "kg_microbe", "mappings"], cwd=kg, check=True
    )


def original_edge(kg):
    directory = kg / "data/merged/20260929"
    require(
        sha((directory / "manifest.json").read_bytes()) == RELEASE_MANIFEST,
        "Different September release",
    )
    with (directory / "merged-kg_edges.tsv").open("rb") as source:
        header = next(source)
        require(sha(header) == EDGE_HEADER, "Different original edge header")
        row = next(islice(source, 649339, 649340))
    require(sha(row) == RELEASE_ROW, "Different original release row")
    return dict(
        zip(
            header.decode().rstrip("\r\n").split("\t"),
            row.decode().rstrip("\r\n").split("\t"),
            strict=True,
        )
    )


def taxon_input(kg):
    with (kg / "data/transformed/ontologies/ncbitaxon_nodes.tsv").open("rb") as taxonomy:
        header = next(taxonomy)
        require(sha(header) == NODE_HEADER, "Different original taxonomy header")
        (node,) = (row for row in taxonomy if row.startswith(TAXON.encode() + b"\t"))
    require(
        sha(node) == NODE_LINE and node.rstrip(b"\r\n").split(b"\t")[2].decode() == NAME,
        "Different original taxon row",
    )
    return header + node


def shape_input(kg, destination):
    digest = hashlib.sha256()
    source_line = None
    with (kg / "data/raw/ncbi_species_summary.jsonl.gz").open("rb") as streams:
        for number, line in enumerate(streams, 1):
            digest.update(line)
            if number == 25023:
                source_line = line
    require(
        digest.hexdigest() == SOURCE and source_line and sha(source_line) == SOURCE_LINE,
        "Different species source",
    )
    record = json.loads(source_line)
    require(record["tax_name"] == NAME, "Different source taxon")
    shape = record["summaries"][154]
    require(shape["name"] == "cell shape", "Different source field")
    record["summaries"] = [shape]
    (destination / "ncbi_species_summary.jsonl").write_text(json.dumps(record) + "\n")

    (destination / "ncbitaxon_nodes.tsv").write_bytes(taxon_input(kg))
    for name, expected in METPO.items():
        data = (kg / "data/raw" / name).read_bytes()
        require(sha(data) == expected, f"Different METPO input: {name}")
        (destination / name).write_bytes(data)
    return shape


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", required=True, type=Path)
    parser.add_argument("--new-run-directory", required=True, type=Path)
    args = parser.parse_args()
    kg = args.kg.resolve(strict=True)
    check_code(kg)
    original = original_edge(kg)
    os.umask(0o077)
    run = args.new_run_directory.resolve()
    run.mkdir(mode=0o700)
    inputs = run / "inputs"
    inputs.mkdir()
    shape = shape_input(kg, inputs)
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(inputs)
    os.environ["KG_MICROBE_METPO_JSON"] = str(inputs / "metpo.json")
    sys.path.insert(0, str(kg))
    from kg_microbe.transform_utils.metatraits import metatraits

    module = kg / "kg_microbe/transform_utils/metatraits/metatraits.py"
    require(Path(metatraits.__file__).resolve() == module, "Wrong imported producer")
    producer = metatraits.MetaTraitsTransform(
        input_dir=inputs, output_dir=run / "producer", use_multiprocessing=False
    )
    producer.run(show_status=False)
    check_code(kg)
    rows = native_rows(producer.output_edge_file, NATIVE_EDGES)
    labels = [
        {key: row[key] for key in ("id", "name", "category")}
        for row in native_rows(producer.output_node_file, NATIVE_NODES)
    ]
    result = {
        "format": "edgemech-plantarum-single-field-producer/1",
        "original_release_ordinal": 649340,
        "original_release_manifest_sha256": RELEASE_MANIFEST,
        "original_edge_header_sha256": EDGE_HEADER,
        "original_release_row_sha256": RELEASE_ROW,
        "original_edge": original,
        "source_sha256": SOURCE,
        "source_line_sha256": SOURCE_LINE,
        "source_jsonl_line_one_based": 25023,
        "source_pointer_within_record": "/summaries/154",
        "source_shape": shape,
        "kg_revision": KG_HEAD,
        "producer_module_sha256": sha(module.read_bytes()),
        "ontology_sha256": METPO,
        "ncbitaxon_row_sha256": NODE_LINE,
        "ncbitaxon_header_sha256": NODE_HEADER,
        "projected_input_sha256": sha((inputs / "ncbi_species_summary.jsonl").read_bytes()),
        "producer_nodes_sha256": NATIVE_NODES,
        "producer_edges_sha256": NATIVE_EDGES,
        "nodes": labels,
        "edges": rows,
        "all_source_release_verified": False,
        "calibration_credit": 0,
        "scientific_credit": 0,
        "production_credit": 0,
    }
    target = run / "readback.json"
    serialized = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    target.write_bytes(serialized)
    saved = target.read_bytes()
    require(saved == serialized, "Cannot reopen producer readback")
    print(sha(saved), target.name)


if __name__ == "__main__":
    main()
