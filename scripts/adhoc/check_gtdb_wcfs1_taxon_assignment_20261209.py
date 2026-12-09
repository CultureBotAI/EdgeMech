"""Check one frozen GTDB assembly-to-species assignment and its queue size, 2026-12-09.

Inputs: KG-Microbe September release, selected-scope masks, retained GTDB taxonomy,
and a saved NCBI Datasets identifier projection. Output: a private single-case JSON
receipt with aggregate counts and a modeling comparison. No graph writes.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import yaml
from intersect_bacdive_review_scope_20261209 import checked
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once

ORDINAL = 15_928_497
ASSEMBLY = "ncbi.assembly:GCF_000203855.3"
SPECIES = "GTDB:s__Lactiplantibacillus_plantarum"
FAMILY = b"\trdfs:subClassOf\tinfores:gtdb\t"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
ROW = "629e61bf7ad7789126685284bef522f453c27ead90a2508d0633dc00b3962500"
ROUTES = "e428ec077cac259f12b711ae3b0db398b4476c4fb0b16cd441a4ddfb631c53dc"
RAW = "12de91fa3b1267cc2aeec843d6b9382aa98175b1e1d64804095eb09db80b3c4f"
AUTHORITY = "97fa15b6f740f06ce738bd5cc60d8a5bf295f7d5d92f567a38ca6d8bb2444d0f"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scan(path, expected, ordinals, *, count_family=False):
    """Hash all bytes while reading only selected data rows and counting the exact family."""
    selected, family, species_family = {}, 0, 0
    with path.open("rb") as stream:
        header = stream.readline()
        keys = header.decode().rstrip("\r\n").split("\t")
        h = hashlib.sha256(header)
        for number, line in enumerate(stream, 1):
            h.update(line)
            if number in ordinals:
                values = line.decode().rstrip("\r\n").split("\t")
                selected[number] = dict(zip(keys, values, strict=True)), hashlib.sha256(line).hexdigest()
            if count_family and line.startswith(b"ncbi.assembly:") and FAMILY in line:
                subj, pred, obj, rel, source, _ = line.split(b"\t", 5)
                if (subj.startswith(b"ncbi.assembly:") and pred == b"biolink:subclass_of" and obj.startswith(b"GTDB:")
                        and rel == b"rdfs:subClassOf" and source == b"infores:gtdb"):
                    family += 1
                    species_family += obj.startswith(b"GTDB:s__")
    require(h.hexdigest() == expected and selected.keys() == ordinals, "Incomplete scan or different TSV")
    return selected, family, species_family


def within(classes, start):
    pending, seen = [start], set()
    while pending:
        term = pending.pop()
        if term not in seen:
            seen.add(term)
            cls = classes[term]
            pending.extend(cls.get("mixins") or [])
            if cls.get("is_a"):
                pending.append(cls["is_a"])
    return seen


def check(kg, scope_dir, ncbi_file):
    published = Path(__file__).resolve().parents[2] / "docs/validation/eligible-citation-routes-full-20261209.json"
    routes = json.loads(checked(published, ROUTES))
    counts = routes["by_source"]["infores:gtdb"]
    require(counts["excluded"] == 0 and counts["eligible"] == counts["overlap"]["neither"], "Scope/lead counts differ")
    folder = kg / "data/merged/20260929"
    release = json.loads(checked(folder / "manifest.json", RELEASE))
    member = "merged-kg_edges.tsv"
    sha = release["members"][member]["sha256"]
    scope = json.loads(checked(scope_dir / "selected-scope-manifest.json", routes["scope_manifest_sha256"]))
    require(scope["release_manifest_sha256"] == RELEASE == routes["release_manifest_sha256"] and
            scope["edge_member_sha256"] == sha == routes["edge_member_sha256"], "Different release/scope")
    [part] = [p for p in scope["partitions"] if p["first"] <= ORDINAL <= p["last"]]
    bits = zlib.decompress(checked(scope_dir / part["file"], part["sha256"]))
    pos = ORDINAL - part["first"]
    require(hashlib.sha256(bits).hexdigest() == part["bitmap_sha256"] and bits[pos // 8] & (1 << (pos % 8)),
            "Occurrence is outside the frozen eligible scope")
    rows, family, species_family = scan(folder / member, sha, {ORDINAL}, count_family=True)
    original, row_sha = rows[ORDINAL]
    require(row_sha == ROW and (original["subject"], original["object"]) == (ASSEMBLY, SPECIES), "Different occurrence")
    oid = occurrence_id(manifest_sha256=RELEASE, member=member, member_sha256=sha, row_number=ORDINAL, row_sha256=ROW)
    nodes, _, _ = scan(folder / "merged-kg_nodes.tsv", release["members"]["merged-kg_nodes.tsv"]["sha256"],
                       {1_777_042, 1_913_266})
    genome, species = nodes[1_913_266][0], nodes[1_777_042][0]
    require((genome["id"], genome["category"], species["id"], species["category"]) ==
            (ASSEMBLY, "biolink:Genome", SPECIES, "biolink:OrganismTaxon"), "Different endpoint roles")
    producer_dir = kg / "data/transformed/gtdb"
    final = json.loads(checked(producer_dir / "source_finalization.json",
                               "387396031d5f5edb8e90fb09608aa63939839d050c2a236c86df364844b76b90"))
    fp = json.loads(checked(producer_dir / "source_fingerprint.json",
                            "5f111366e9b432c102eecac3dab2b5177c35380452d26ed01987878acbf25df2"))
    for marker in release["provenance"]["configured_source_markers"]["gtdb"].split():
        key, prefix = marker.split("=")
        value = fp["schema"]["digest"] if key == "schema" else fp[key]
        require(value.startswith(prefix), "Different producer")
    producer, _, _ = scan(producer_dir / "edges.tsv", final["members"]["edges.tsv"]["sha256"], {295_290})
    p, p_sha = producer[295_290]
    require(all(original[key] == value for key, value in p.items()), "Finalized producer differs")
    with (kg / "data/raw/gtdb/bac120_taxonomy.tsv").open("rb") as stream:
        h, hits = hashlib.sha256(), []
        for n, line in enumerate(stream, 1):
            h.update(line)
            if line.startswith(b"RS_GCF_000203855.3\t"):
                hits.append((n, line.rstrip().split(b";")[-1].decode()))
    require(h.hexdigest() == RAW and hits == [(225_173, "s__Lactiplantibacillus plantarum")], "GTDB taxonomy differs")
    ncbi = json.loads(checked(ncbi_file, AUTHORITY))
    [record] = ncbi["reports"]
    require(ncbi["total_count"] == 1 and record["accession"] == ASSEMBLY.split(":")[1]
            and record["organism"] == "Lactiplantibacillus plantarum WCFS1" and record["taxid"] == 220668
            and "ncbi.assembly:" + record["paired_accession"] == genome["same_as"], "NCBI authority differs")
    schema = hashlib.sha256()
    for name in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = f"data/raw/{name}"
        data = (kg / rel).read_bytes()
        schema.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
        if name == "biolink-model.yaml":
            model = yaml.safe_load(data)
    require(schema.hexdigest() == release["provenance"]["repository_schema"]["digest"] and model["version"] == "4.4.2",
            "Different Biolink model")
    subj, obj = within(model["classes"], "genome"), within(model["classes"], "organism taxon")
    modeling = {}
    for name in ("subclass of", "in taxon"):
        slot = model["slots"][name]
        modeling[name] = {"subject_fits": slot["domain"] in subj, "object_fits": slot["range"] in obj}
    require("RO:0002162" in model["slots"]["in taxon"]["exact_mappings"], "Different in-taxon mapping")
    return {"occurrence_id": oid, "release_ordinal": ORDINAL, "release_row_sha256": ROW,
            "eligible": True, "eligible_gtdb_no_measured_lead": counts["eligible"],
            "eligible_gtdb_assembly_subclass_gtdb": family, "of_which_species_targets": species_family,
            "finalized_producer_ordinal": 295290, "finalized_producer_row_sha256": p_sha,
            "retained_gtdb_raw_line": hits[0][0], "ncbi_authority_projection_sha256": AUTHORITY,
            "membership_confirmed_by_identifiers": True, "biolink_4_4_2_endpoint_checks": modeling,
            "later_release_verified": False, "scientific_review_credit": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("kg", "scope", "ncbi", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    payload = encoded(check(args.kg, args.scope, args.ncbi))
    save_once(args.output, payload)
    checksum = hashlib.sha256(payload).hexdigest()
    checked(args.output, checksum)
    print(checksum)
