"""Check taxon, deposit and source scope for September ordinal 2,549,277, 2026-12-09.

Inputs are the historical KG data, #473 build proof, #390 raw projection, original
census shard and scope directory. Output is one private bibliographic source case.
"""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path

import pyarrow.parquet as pq
from check_metatraits_embedded_atcc_20261209 import checked, eligibility, resolve, sha
from screen_metatraits_direct_strain_taxids_20261209 import BUILD, RAW_TAXONOMY
from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    nested_entries,
    raw_accessions,
    require,
)

ORDINAL = 2549277
OCC = (
    "urn:kg-microbe:occurrence:v1:10042d43a1dac7dae7a65c02a84345a71849c5037717acad36f241c358c15af0"
)
ROW = "c7749aca9b6248e80faf677d90db157f2053e61f18b16068dd310255776512b0"
SHARD = "ce6703bfee6a9c8c87c74d743b92aa71157aa44d543f134eb76d0884e1c463be"
GTDB = "1650d3164666e5839c20ee15d82511909a5bbd5269035a7b564b9048dd777893"
SPECIES, ID, INDEX, BID = "Mesorhizobium australicum", 754035, 56433, 133469


def release(shard, scope):
    data = checked(shard.read_bytes(), SHARD)
    [r] = pq.read_table(io.BytesIO(data), filters=[("row_number", "=", ORDINAL)]).to_pylist()
    require(
        (r["occurrence_id"], r["row_sha256"], sha(r["source_row"])) == (OCC, ROW, ROW),
        "Original identity differs",
    )
    row = {"data_ordinal": ORDINAL, "occurrence_id": OCC, "original_row_sha256": ROW}
    eligibility(scope, [row])
    require(row["eligible"], "Outside the selected release population")
    row["cells"] = r["source_row"].decode().rstrip("\r\n").split("\t")
    return row


def producer(root, bound, original):
    digest = hashlib.sha256()
    retained = []
    with (root / "transformed/metatraits_gtdb/edges.tsv").open("rb") as f:
        header = next(f)
        digest.update(header)
        for i, line in enumerate(f, 1):
            digest.update(line)
            if i == 1669302:
                data = line.decode().rstrip("\r\n").split("\t")
                if data != [original["cells"][j] for j in (0, 1, 2, 3, 4, 5, 6, 10, 21, 27, 28)]:
                    raise ValueError("Producer and release differ")
                retained.append(
                    {
                        "ordinal": i,
                        "sha256": sha(line),
                        "header": header.decode().strip().split("\t"),
                        "cells": data,
                    }
                )
    if digest.hexdigest() != bound["members"]["edges.tsv"]["sha256"] or len(retained) != 1:
        raise ValueError("Producer release witness failed")
    return retained[0]


def summary(root, bound):
    src = bound["rank_files"]["species"]
    data = checked((root / "raw" / src["name"]).read_bytes(), src["sha256"])
    found = []
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
        for n, line in enumerate(f, 1):
            if SPECIES.encode() not in line:
                continue
            record = json.loads(line)
            if record["tax_name"] == SPECIES:
                found.append(
                    {
                        "line": n,
                        "sha256": sha(line),
                        "source_keys": sorted(record),
                        "tax_name": record["tax_name"],
                        "shape": [
                            {"index": i, **x}
                            for i, x in enumerate(record["summaries"])
                            if x["name"].casefold() == "cell shape"
                        ],
                    }
                )
    if len(found) != 1 or len(found[0]["shape"]) != 1:
        raise ValueError("Expected one original GTDB summary and one shape field")
    return found[0]


def cluster(root):
    compressed = checked((root / "raw/gtdb/bac120_metadata.tsv.gz").read_bytes(), GTDB)
    selected = []
    members = set()
    cluster_taxids = set()
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:
        head = next(f).decode().rstrip("\r\n").split("\t")
        columns = {
            x: head.index(x)
            for x in (
                "accession",
                "ncbi_genbank_assembly_accession",
                "ncbi_taxid",
                "ncbi_species_taxid",
                "ncbi_strain_identifiers",
                "gtdb_taxonomy",
            )
        }
        for i, line in enumerate(f, 1):
            if SPECIES.encode() not in line and b"\t754035\t" not in line:
                continue
            cells = line.decode().rstrip("\r\n").split("\t")
            values = {k: cells[j] for k, j in columns.items()}
            values["gtdb_species"] = values.pop("gtdb_taxonomy").rsplit(";", 1)[-1]
            if values["gtdb_species"] == "s__" + SPECIES:
                members.add(values["accession"])
                cluster_taxids.add(values["ncbi_taxid"])
            if values["ncbi_taxid"] == str(ID):
                selected.append({"data_ordinal": i, "row_sha256": sha(line), **values})
    require(len(selected) == 1 and selected[0]["accession"] in members, "No unique target member")
    return {
        "cluster_assemblies": len(members),
        "cluster_taxids": len(cluster_taxids),
        "target": selected[0],
    }


def original_bacdive(root, projection):
    compressed = checked(projection.read_bytes(), RAW_TAXONOMY)
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        [stored] = [item for line in stream if (item := json.loads(line))["record_index"] == INDEX]
    found = []
    for position, raw in iter_records(root / "raw/bacdive_strains.json"):
        if position != INDEX:
            continue
        general = raw["General"]
        require(stored["bacdive_id"] == general["BacDive-ID"] == BID, "BacDive identity differs")
        [numeric] = [x for x in stored["numeric"] if x["id"] == ID]
        numeric_raw = resolve(raw, numeric["owner"].split("/")[2:])
        require(
            numeric_raw["NCBI tax id"] == ID
            and numeric_raw["Matching level"] == numeric["level"] == "strain",
            "Raw strain rank or identifier differs",
        )
        names = raw["Name and taxonomic classification"]
        require(names["species"] == SPECIES, "Raw species differs")
        mentions = stored["record_doi_inventory"]
        for mention in mentions:
            value = resolve(raw, mention["pointer"].split("/")[2:])
            require(
                value[mention["start"] : mention["end"]] == mention["literal"], "DOI span differs"
            )
        shapes = []
        for ptr, obs in nested_entries(
            raw.get("Morphology", {}), "cell morphology", f"/{INDEX}/Morphology"
        ):
            if "cell shape" not in obs:
                continue
            refs = obs.get("@ref", [])
            refs = refs if isinstance(refs, list) else [refs]
            matching = []
            for p, r in nested_entries(raw, "Reference", f"/{INDEX}"):
                if str(r.get("@id")) in {str(v) for v in refs}:
                    matching.append(
                        {
                            "pointer": p,
                            "id": r.get("@id"),
                            "doi_mentions": [
                                x
                                for x in mentions
                                if x["role"] == "reference_doi" and x["pointer"].startswith(p + "/")
                            ],
                        }
                    )
            shapes.append(
                {
                    "pointer": ptr + "/cell shape",
                    "literal": obs["cell shape"],
                    "source_ref": obs.get("@ref"),
                    "reference_entries": matching,
                }
            )
        found.append(
            {
                "index": INDEX,
                "bacdive_id": BID,
                "species": names["species"],
                "designation": names.get("strain designation"),
                "deposits": [
                    {"pointer": ptr, "literal": val} for ptr, val, _ in raw_accessions(raw, INDEX)
                ],
                "numeric": numeric,
                "record_doi_mentions": mentions,
                "shape_owners": shapes,
            }
        )
    [result] = found
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("kg-data", "build", "shard", "scope", "taxonomy"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    bound = json.loads(checked(args.build.read_bytes(), BUILD))["producers"]["metatraits_gtdb"]
    original = release(args.shard, args.scope)
    evidence = {
        "release": original,
        "producer": producer(args.kg_data, bound, original),
        "raw_summary": summary(args.kg_data, bound),
        "gtdb_members": cluster(args.kg_data),
        "bacdive": original_bacdive(args.kg_data, args.taxonomy),
        "pins": {
            "raw": RAW_SHA,
            "projection": RAW_TAXONOMY,
            "gtdb": GTDB,
            "shard": SHARD,
            "build": BUILD,
        },
        "new_route_assignments": 0,
        "scientific_credit": 0,
    }
    print(json.dumps(evidence, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
