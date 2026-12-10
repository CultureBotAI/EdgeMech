"""Replay the signed API ZYM fields of BacDive 6810 for assay-metadata #24 and EdgeMech #569.

Read the pinned source span and kit files. Write one native graph and its private readback.
The direct-only control retains the separately sourced enzyme array. 2026-12-10.
"""

import argparse
import csv
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay_valine_well_20261210 as replay  # noqa: E402
from prepare_bacdive_citation_20261208 import save_once  # noqa: E402

PARENT_KIT = replay.CANDIDATE
NEW_KIT = "b742efd2f66de3a88bdb1ddb6ddcab4084c698b1b096bdb061d9c159058751c0"
ARMS = {
    "september": (replay.previous.KG_REV, replay.previous.BASE_SHA),
    "parent-old": (replay.CURRENT, PARENT_KIT),
    "parent-new": (replay.CURRENT, NEW_KIT),
    "fixed-new": (replay.REPAIR, NEW_KIT),
    "fixed-direct": (replay.REPAIR, NEW_KIT),
}
WELLS = ("Alkaline phosphatase", "Acid phosphatase", "Naphthol-AS-BI-phosphohydrolase")
VALUES = dict(zip(WELLS, ("-", "+", "+"), strict=True))
ENZYMES = {
    6: ("naphthol-AS-BI-phosphohydrolase", "+", None),
    8: ("acid phosphatase", "+", "3.1.3.2"),
    14: ("alkaline phosphatase", "-", "3.1.3.1"),
}
SUBJECT = "kgmicrobe.strain:bacdive_6810"
ASSAYS = ["kgmicrobe.assay:API_zym_" + label.replace(" ", "_") for label in WELLS]
POS, NEG = "METPO:2000302", "METPO:2000303"
EC, GO = "EC:3.1.3.1", "GO:0004035"
ACID_EC, ACID_GO = "EC:3.1.3.2", "GO:0003993"
HISTORICAL_NODES = "b22abe69c409d23c5fcaf940dc82e1fa8f22272f31b691c69276db88cafea3cb"
MAINTAINED_NODES = "ec1d877819f80017b69c66f92d339b71c808c11888ced871071fc58bdf030bf1"
SORTED_EDGES = {
    "september": "d6e56477d211aca8402ed97adc4f51ca4fb1648573257ade7923846ad985ccef",
    "parent-old": "3b2620af32e1e4ea838b190b4332aa5a671fb1a1f47ae6552e83f54d24a2e2d4",
    "parent-new": "8decb737962cee6a4c252fcd0b5bba6459d0e070c529d1ba7f32417e9696abe7",
    "fixed-new": "ce5f307179d43de3fdb7a09bef2d589b640c5f20dab7a00de27eb57a4b4988ce",
    "fixed-direct": "b9087ddfa3a38d8511053b17edd82089f89625f909aac1c973f0ffcbbac7cc37",
}


def projection(record, *, direct_only):
    replay.previous.require(record["General"]["BacDive-ID"] == 6810, "Wrong BacDive record")
    source = record["Physiology and metabolism"]
    kit = source["API zym"]
    replay.previous.require(
        kit["@ref"] == 121401 and all(kit[name] == sign for name, sign in VALUES.items()),
        "Different source wells or owner",
    )
    enzymes = []
    for index, expected in ENZYMES.items():
        entry = source["enzymes"][index]
        replay.previous.require(
            (entry["value"], entry["activity"], entry.get("ec")) == expected
            and entry["@ref"] == 68382,
            "Different derived enzyme entry",
        )
        enzymes.append(entry)
    refs = [r for r in record["Reference"] if r["@id"] in (68382, 121401)]
    replay.previous.require(sorted(r["@id"] for r in refs) == [68382, 121401], "Ambiguous owner")
    owners = {r["@id"]: r for r in refs}
    replay.previous.require(
        owners[68382]["title"] == "Automatically annotated from API zym"
        and "CIP 106144" in owners[121401]["catalogue"],
        "Different reference role",
    )
    fields = {"enzymes": enzymes}
    if not direct_only:
        fields["API zym"] = {"@ref": kit["@ref"], **{name: kit[name] for name in WELLS}}
    return {"General": {"BacDive-ID": 6810}, "Physiology and metabolism": fields, "Reference": refs}


def expected_edges(arm):
    positive = {(ACID_EC, POS)}
    negative = {(EC, NEG)}
    if arm != "fixed-direct":
        positive.update({(ACID_GO, POS), (ASSAYS[1], POS)})
        negative.update({(GO, NEG), (ASSAYS[0], NEG)})
        if arm != "parent-new":
            positive.add((ASSAYS[2], POS))
        if arm in ("september", "parent-old"):
            positive.update({(EC, POS), (GO, POS)})
    return positive | negative


def verify_graph(directory, arm):
    result = {}
    tables = {}
    for table in ("edges", "nodes"):
        raw = (directory / f"{table}.tsv").read_bytes()
        records = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
        tables[table] = records
        result[table] = {
            "raw_sha256": replay.previous.digest(raw),
            "count": len(records),
            "sorted_rows_sha256": replay.previous.digest(
                b"".join(sorted(raw.splitlines(keepends=True)))
            ),
        }
    nodes = {row["id"]: row for row in tables["nodes"]}
    replay.previous.require(
        all(nodes[well]["category"] == "biolink:Procedure" for well in ASSAYS),
        "A well lost its Procedure identity",
    )
    strain_rows = [e for e in tables["edges"] if e["subject"] == SUBJECT]
    counts = Counter((e["object"], e["predicate"]) for e in strain_rows)
    replay.previous.require(
        counts == Counter(expected_edges(arm)), "Unexpected signed strain identities or multiplicity"
    )
    replay.previous.require(
        all(
            e["knowledge_level"] == "observation"
            and e["primary_knowledge_source"] == "infores:bacdive"
            and e["publications"] == "https://bacdive.dsmz.de/strain/6810"
            for e in strain_rows
        ),
        "Unexpected source or observation metadata",
    )
    for index, well in enumerate(ASSAYS):
        targets = {
            e["object"]
            for e in tables["edges"]
            if e["subject"] == well
            and e["predicate"] == "MICRO:0001206"
            and e["primary_knowledge_source"] == "infores:assay-metadata"
        }
        expected = {EC, GO} if index == 0 else {ACID_EC, ACID_GO}
        if index == 2:
            expected = {EC, GO} if arm in ("september", "parent-old") else set()
        replay.previous.require(targets == expected, "Wrong kit target annotation")
    node_hash = HISTORICAL_NODES if arm == "september" else MAINTAINED_NODES
    replay.previous.require(
        result["nodes"]["sorted_rows_sha256"] == node_hash
        and result["edges"]["sorted_rows_sha256"] == SORTED_EDGES[arm],
        "Native graph rows differ outside the accepted comparison",
    )
    return result, strain_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=ARMS, required=True)
    for key in ("kg-code", "kg-data", "kit", "out"):
        parser.add_argument(f"--{key}", required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    args.kg_revision, kit_digest = ARMS[args.arm]
    os.umask(0o077)
    args.out.mkdir(mode=0o700)
    raw, sha = replay.original_record(
        args.kg_data / "data/raw/bacdive_strains.json", 104576098, 21915
    )
    record = projection(raw, direct_only=args.arm == "fixed-direct")
    kit = json.loads(replay.previous.checked(args.kit, kit_digest))["api_kits"][0]
    wells = [kit["wells"][i] for i in (1, 10, 11)]
    replay.previous.require(
        kit["kit_name"] == "API zym" and tuple(w["name"] for w in wells) == WELLS,
        "Wrong kit positions",
    )
    replay.run_native(args, {"api_kits": [{**kit, "wells": wells}]}, record)
    graph, signed = verify_graph(args.out / "transformed/bacdive", args.arm)
    receipt = {
        "arm": args.arm,
        "kg_revision": args.kg_revision,
        "complete_kit_source_sha256": kit_digest,
        "bacdive_source_sha256": replay.RAW,
        "record_index": 6776,
        "record_sha256": sha,
        "record_id": 6810,
        "source_field_projection": record,
        "graph": graph,
        "signed_strain_rows": signed,
        "scientific_credit": 0,
    }
    encoded = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    dest = args.out / "receipt.json"
    save_once(dest, encoded)
    replay.read_private(dest, encoded)
    print(replay.previous.digest(encoded))


if __name__ == "__main__":
    main()
