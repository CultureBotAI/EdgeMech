"""Project a September GTDB–MetaTraits taxon-label mapping for ordinary review.

2026-12-11, EdgeMech coverage. Inputs are a verified physical identity, the
released edge, the producer TSVs, the original summary name and the GTDB
taxonomy tables. Output is one exclusive case JSON with identifier evidence.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from kg_microbe_curation.identity import occurrence_id

SOURCE = "infores:gtdb-metatraits"
PREDICATE = "biolink:subclass_of"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
MEMBER = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
PINS = {
    "transformed/metatraits_gtdb/edges.tsv": "5e6fa7e941838b8ed3280f159d52fdbf431a2e663bce6be0db549176aae0ff28",
    "transformed/metatraits_gtdb/nodes.tsv": "e276a8f7422334cf341f29475ea15e9dbdf94c6689cda86cf727bd029d8393f9",
    "raw/gtdb_species_summary.jsonl.gz": "cb2fa59208200105a9473b792c94a45ae41abc24583a37eeaec4c5e4c3d84a63",
    "raw/gtdb/bac120_taxonomy.tsv": "12de91fa3b1267cc2aeec843d6b9382aa98175b1e1d64804095eb09db80b3c4f",
    "raw/gtdb/ar53_taxonomy.tsv": "f20b8005ba2e0363ae00a3169211155f6b869787f6053a43e2558ced18acd844",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fields(header, row):
    return dict(zip(header.decode().rstrip("\n").split("\t"), row.decode().rstrip("\n").split("\t"), strict=True))


def selected_tsv(path, pin, prefix):
    hits = []
    with path.open("rb") as stream:
        header = next(stream)
        hasher = hashlib.sha256(header)
        for number, line in enumerate(stream, 2):
            hasher.update(line)
            if line.startswith(prefix):
                hits.append({"physical_line": number, "sha256": digest(line), "fields": fields(header, line)})
    require(hasher.hexdigest() == pin and len(hits) == 1, "Expected one record in the pinned TSV")
    return hits[0]


def source_name(path, pin, name):
    hits = []
    with path.open("rb") as raw:
        require(hashlib.file_digest(raw, "sha256").hexdigest() == pin, "Species summary digest changed")
        raw.seek(0)
        with gzip.GzipFile(fileobj=raw) as stream:
            for number, line in enumerate(stream, 1):
                if name.encode() in line and json.loads(line).get("tax_name") == name:
                    hits.append({"physical_line": number, "field": "tax_name", "value": name,
                                 "complete_line_sha256": digest(line)})
    require(len(hits) == 1, "Expected one source summary name")
    return hits[0]


def taxonomy(data, hint, target):
    hits = []
    prefix = re.compile(rb"(?:GB_GCA_|RS_GCF_)" + hint.encode() + rb"\.[0-9]+\t")
    for rel in ("raw/gtdb/bac120_taxonomy.tsv", "raw/gtdb/ar53_taxonomy.tsv"):
        hasher = hashlib.sha256()
        with (data / rel).open("rb") as stream:
            for number, raw in enumerate(stream, 1):
                hasher.update(raw)
                if prefix.match(raw):
                    accession, lineage = raw.decode().rstrip("\n").split("\t")
                    levels = lineage.split(";")
                    require(len(levels) == 7 and levels[6].startswith("s__"), "Invalid terminal species")
                    hits.append({"file": rel, "physical_line": number, "sha256": digest(raw),
                                 "accession": accession, "species": levels[6]})
        require(hasher.hexdigest() == PINS[rel], "Taxonomy table changed")
    require(len(hits) == 1 and "GTDB:" + hits[0]["species"].replace(" ", "_") == target,
            "The accession hint did not uniquely reproduce the released target")
    return hits[0]


def project(args):
    receipt = args.physical.read_bytes()
    require(digest(receipt) == args.physical_sha256, "Physical receipt differs")
    cases = [r for r in json.loads(receipt)["rows"] if type(r["ordinal"]) is int and r["ordinal"] == args.ordinal]
    require(len(cases) == 1, "Expected one matching physical row")
    case = cases[0]
    require(case["eligible"] is True and all(case[k] is False for k in
            ("historical_overlap", "frozen_overlap", "already_observed")), "Original is held or outside scope")
    release = args.data / "merged/20260929"
    manifest = (release / "manifest.json").read_bytes()
    require(digest(manifest) == RELEASE and json.loads(manifest)["members"]["merged-kg_edges.tsv"]["sha256"] == MEMBER,
            "Release manifest differs")
    with (release / "merged-kg_edges.tsv").open("rb") as stream:
        header = next(stream)
        raw = next(line for ordinal, line in enumerate(stream, 1) if ordinal == args.ordinal)
    row_hash = digest(raw)
    urn = occurrence_id(manifest_sha256=RELEASE, member="merged-kg_edges.tsv", member_sha256=MEMBER,
                        row_number=args.ordinal, row_sha256=row_hash)
    require(row_hash == case["row_sha256"] and urn == case["occurrence_id"], "Physical release identity differs")
    edge = fields(header, raw)
    require((edge["primary_knowledge_source"], edge["predicate"], edge["relation"], edge["publications"]) ==
            (SOURCE, PREDICATE, "rdfs:subClassOf", ""), "Unexpected released mapping")
    source, target = edge["subject"], edge["object"]
    require(source != target and all(t.startswith("GTDB:s__") for t in (source, target)), "Unexpected endpoints")
    edge_path = "transformed/metatraits_gtdb/edges.tsv"
    node_path = "transformed/metatraits_gtdb/nodes.tsv"
    summary_path = "raw/gtdb_species_summary.jsonl.gz"
    prefix = "\t".join((source, PREDICATE, target, "")).encode()
    producer = selected_tsv(args.data / edge_path, PINS[edge_path], prefix)
    require(all(edge[key] == value for key, value in producer["fields"].items()), "Producer/release difference")
    node = selected_tsv(args.data / node_path, PINS[node_path], (source + "\t").encode())
    name = node["fields"]["name"]
    require(node["fields"]["category"] == "biolink:OrganismTaxon" and
            source == "GTDB:s__" + name.replace(" ", "_"), "Source node differs")
    hints = re.findall(r"\bsp([0-9]{9})\b", name)
    require(len(hints) == 1, "Expected one numeric accession hint")
    return {"ordinal": args.ordinal, "occurrence_id": case["occurrence_id"], "release_line": args.ordinal + 1,
            "released_row_sha256": case["row_sha256"], "release_fields": edge, "producer": producer,
            "producer_subject": node, "native_summary": source_name(args.data / summary_path, PINS[summary_path], name),
            "taxonomy": taxonomy(args.data, hints[0], target), "numeric_accession_hint": hints[0],
            "input_pins": {**PINS, "merged/20260929/manifest.json": RELEASE,
                           "merged/20260929/merged-kg_edges.tsv": MEMBER}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "physical", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--physical-sha256", required=True)
    parser.add_argument("--ordinal", type=int, required=True)
    args = parser.parse_args()
    payload = (json.dumps(project(args), indent=2, sort_keys=True) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=args.out.parent) as dest:
        dest.write(payload)
        dest.flush()
        os.fsync(dest.fileno())
        os.link(dest.name, args.out)
    require(args.out.read_bytes() == payload, "Persisted case differs")
