"""Run one original WSM2073-summary field through the native GTDB MetaTraits producer.

Inputs are a pinned KG-Microbe revision, September data and the authenticated #491
source proof. The scratch contains only the one summary, identity inputs, native
outputs and a run receipt. This is a producer candidate, 2026-12-09.
"""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import require

HEAD = "eea874265c1a08d02aa84ed55f61350b30eb4407"
CANDIDATE = "e3c92bd8aa4fcf985214f4b042e07de44631ad73"
FIX = "5420a4c298d8d364b3e07d899a4b26924926d5d0"
SOURCE = "b0baaab98932c2ddbbe85fb55518a0e35f251c6946374feae019b96b91d0f45e"
GUARD = "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a"
TAXA = "e847c7d291320ed80785976e4a7eadbfadde5456245bc77a88bf291fe87eb3fb"
CANONICAL = "c1df2471e5482cbf42bba2b765610dc83c237f5756263b4e1372c732fd976dc1"
SPECIES = "Mesorhizobium australicum"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def original(path, pin):
    data = path.read_bytes()
    require(sha(data) == pin, f"Wrong input bytes: {path.name}")
    return data


def code(kg, expected):
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=kg, text=True).strip()
    require(commit == expected, "Wrong KG-Microbe revision")
    subprocess.run(["git", "merge-base", "--is-ancestor", HEAD, commit], cwd=kg, check=True)
    subprocess.run(["git", "merge-base", "--is-ancestor", FIX, commit], cwd=kg, check=True)
    subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", "kg_microbe", "mappings"], cwd=kg, check=True
    )


def isolate(source_data, inputs, evidence, pins):
    raw = source_data / "raw"
    summary = evidence["raw_summary"]
    archive = "gtdb_species_summary.jsonl.gz"
    compressed = original(raw / archive, pins[archive]["sha256"])
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        [line] = [line for n, line in enumerate(stream, 1) if n == summary["line"]]
    require(sha(line) == summary["sha256"], "Different original species line")
    entry = json.loads(line)
    field = entry["summaries"][118]
    require(
        entry["tax_name"] == SPECIES and {"index": 118, **field} == summary["shape"][0],
        "Wrong summary field",
    )
    entry["summaries"] = [field]
    (inputs / "gtdb_species_summary.jsonl").write_text(json.dumps(entry) + "\n")

    gtdb = inputs / "gtdb"
    gtdb.mkdir()
    members = {}
    each = {}
    target = evidence["gtdb_members"]["target"]
    target_prefix = (target["accession"] + "\t").encode()
    target_rows = []
    for group in ("bac120", "ar53"):
        name = group + "_metadata.tsv.gz"
        data = original(raw / "gtdb" / name, pins["gtdb/" + name]["sha256"])
        rows = []
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:
            hdr = next(f).decode().strip().split("\t")
            columns = ("accession", "gtdb_taxonomy", "ncbi_taxid", "ncbi_species_taxid")
            pos = [hdr.index(k) for k in columns]
            for line in f:
                if SPECIES.encode() not in line and not line.startswith(target_prefix):
                    continue
                parts = line.decode().rstrip("\r\n").split("\t")
                accession, taxonomy, taxid, parent = (parts[j] for j in pos)
                if accession == target["accession"]:
                    target_rows.append((sha(line), parent))
                if taxonomy.rsplit(";", 1)[-1] == "s__" + SPECIES:
                    require(accession not in members, "Duplicate GTDB accession")
                    members[accession] = taxid
                    rows.append([accession, taxonomy, taxid, parent])
        fields = "\t".join(columns) + "\n" + "".join("\t".join(r) + "\n" for r in rows)
        (gtdb / name).write_bytes(gzip.compress(fields.encode(), mtime=0))
        each[group] = len(rows)
        taxonomy_member = group + "_taxonomy.tsv"
        data = original(raw / "gtdb" / taxonomy_member, pins["gtdb/" + taxonomy_member]["sha256"])
        taxonomy_rows = [
            line
            for line in io.BytesIO(data)
            if SPECIES.encode() in line and line.rstrip().split(b"\t")[0].decode() in members
        ]
        (gtdb / taxonomy_member).write_bytes(b"".join(taxonomy_rows))
    require(
        target_rows == [(target["row_sha256"], target["ncbi_species_taxid"])],
        "Conflicting or missing original assembly identity across the GTDB metadata files",
    )
    require(
        each == {"bac120": 17, "ar53": 0} and len(set(members.values())) == 17,
        "Wrong original cluster",
    )
    require(
        members[evidence["gtdb_members"]["target"]["accession"]] == "754035",
        "Missing original strain",
    )
    data = original(source_data / "transformed/ontologies/ncbitaxon_nodes.tsv", TAXA)
    sep = data.index(b"\n") + 1
    kept = []
    ids = {("NCBITaxon:" + x).encode() for x in members.values()}
    for line in io.BytesIO(data[sep:]):
        cells = line.split(b"\t", 3)
        if cells[0] in ids or cells[2].lower() == SPECIES.lower().encode():
            kept.append(line)
    (inputs / "ncbitaxon_nodes.tsv").write_bytes(data[:sep] + b"".join(kept))
    for name in ("metpo.json", "metpo_sheet.tsv", "metpo-properties.tsv", "NCBI2GTDB.tsv.gz"):
        (inputs / name).write_bytes(original(raw / name, pins[name]["sha256"]))
    return each


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(2**20), b""):
            h.update(block)
    return h.hexdigest()


def snapshot_auxiliary(source, destination, pin):
    """Copy to a new private regular file and authenticate the bytes the producer can open."""
    with source.open("rb") as origin, os.fdopen(
        os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as target:
        for block in iter(lambda: origin.read(2**20), b""):
            target.write(block)
    require(file_sha(destination) == pin, "Wrong auxiliary producer input")


def check_output(tables, commit):
    """Check the complete one-edge identity and both declarations at the requested revision."""
    require(commit in {HEAD, CANDIDATE}, "Unknown producer revision")
    subject = "NCBITaxon:754035" if commit == HEAD else "GTDB:s__Mesorhizobium_australicum"
    edges = tables["edges"]["rows"]
    require(len(edges) == 1, "Wrong number of native assertions")
    edge = edges[0]
    require(
        (
            edge["subject"],
            edge["predicate"],
            edge["object"],
            edge["relation"],
            edge["primary_knowledge_source"],
            edge["knowledge_level"],
            edge["agent_type"],
            edge["has_percentage"],
        )
        == (
            subject,
            "biolink:has_phenotype",
            "METPO:1000681",
            "RO:0002200",
            "infores:gtdb-metatraits",
            "observation",
            "automated_agent",
            "100.0",
        ),
        "Wrong native assertion",
    )
    nodes = tables["nodes"]["rows"]
    require(
        len(nodes) == 2 and {n["id"] for n in nodes} == {subject, "METPO:1000681"},
        "Wrong native declarations",
    )
    taxon = next(n for n in nodes if n["id"] == subject)
    require(
        taxon["name"] == SPECIES and taxon["category"] == "biolink:OrganismTaxon",
        "Wrong taxon declaration",
    )
    shape = next(n for n in nodes if n["id"] == "METPO:1000681")
    require(
        shape["name"] == "rod shaped" and shape["category"] == "biolink:PhenotypicQuality",
        "Wrong shape declaration",
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "guard", "evidence", "new-directory"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument(
        "--source-data", type=Path, help="Frozen KG data directory, defaults to the checkout's data"
    )
    p.add_argument("--kg-commit", default=HEAD, choices=[HEAD, CANDIDATE])
    args = p.parse_args()
    kg = args.kg.resolve(strict=True)
    source_data = (args.source_data or (kg / "data")).resolve(strict=True)
    code(kg, args.kg_commit)
    evidence = json.loads(original(args.evidence, SOURCE))
    pins = json.loads(original(args.guard, GUARD))["scientific"]
    os.umask(0o077)
    out = args.new_directory.resolve()
    out.mkdir(mode=0o700)
    inputs = out / "inputs"
    outputs = out / "producer"
    inputs.mkdir()
    (outputs / "gtdb").mkdir(parents=True)
    groups = isolate(source_data, inputs, evidence, pins)
    auxiliaries = {
        inputs / "taxdump.tar.gz": (
            source_data / "raw/taxdump.tar.gz",
            pins["taxdump.tar.gz"]["sha256"],
        ),
        outputs / "gtdb/edges.tsv": (source_data / "transformed/gtdb/edges.tsv", CANONICAL),
    }
    for destination, (source, pin) in auxiliaries.items():
        snapshot_auxiliary(source, destination, pin)
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(inputs)
    os.environ["KG_MICROBE_METPO_JSON"] = str(inputs / "metpo.json")
    sys.path.insert(0, str(kg))
    from kg_microbe.transform_utils.metatraits import metatraits
    from kg_microbe.transform_utils.metatraits_gtdb import metatraits_gtdb

    child = metatraits_gtdb.MetaTraitsGTDBTransform
    require(issubclass(child, metatraits.MetaTraitsTransform), "Unexpected native producer")
    modules = {}
    for name, module in (("metatraits", metatraits), ("metatraits_gtdb", metatraits_gtdb)):
        path = kg / "kg_microbe/transform_utils" / name / (name + ".py")
        require(Path(module.__file__).resolve() == path, "Unexpected native module path")
        modules[name] = file_sha(path)
    instance = child(input_dir=inputs, output_dir=outputs, use_multiprocessing=False)
    instance.run(show_status=False)
    code(kg, args.kg_commit)
    for destination, (_, pin) in auxiliaries.items():
        require(file_sha(destination) == pin, "Auxiliary input changed during native run")
    tables = {}
    for name, path in (("edges", instance.output_edge_file), ("nodes", instance.output_node_file)):
        raw = Path(path).read_bytes()
        rows = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
        require(bool(rows), "Empty native table")
        tables[name] = {"sha256": sha(raw), "rows": rows}
    check_output(tables, args.kg_commit)
    result = {
        "release_ordinal": evidence["release"]["data_ordinal"],
        "release_row_sha256": evidence["release"]["original_row_sha256"],
        "original_producer": evidence["producer"],
        "source_sha256": SOURCE,
        "generation_input_guard_sha256": GUARD,
        "kg_revision": args.kg_commit,
        "inherited_fix": FIX,
        "native_modules": modules,
        "gtdb_metadata_counts": groups,
        "native_tables": tables,
        "raw_shape": evidence["raw_summary"],
        "native_observation_donor": "unresolved",
        "scientific_credit": 0,
        "calibration_credit": 0,
        "production_credit": 0,
        "all_source_release_verified": False,
    }
    payload = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    target = out / "readback.json"
    with target.open("xb") as written:
        written.write(payload)
    saved = target.read_bytes()
    require(saved == payload, "Private readback differs")
    print(sha(saved))


if __name__ == "__main__":
    main()
