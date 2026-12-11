"""Count September GTDB–MetaTraits taxonomy and namespace edges after one real local control.

Inputs are September release, selected scope, retained producer/GTDB sources and local
operator records. Output a private neutral 14809149 packet and operator denominator
report. Only identity columns from native sources are projected. 2026-12-11.
"""

import argparse
import gzip
import hashlib
import json
import re
import subprocess
import zlib
from collections import Counter
from pathlib import Path

from nonblind_six_axis_coverage_20261209 import (
    MANIFEST,
    MEMBER,
    MEMBER_SHA,
    SCOPE,
    pinned,
    private_readback,
    require,
    sha,
)
from prepare_bacdive_citation_20261208 import encoded as encode
from prepare_bacdive_citation_20261208 import save_once

SOURCE = b"infores:gtdb-metatraits"
ROUTES = {
    b"biolink:subclass_of": (b"GTDB:", b"rdfs:subClassOf"),
    b"biolink:close_match": (b"NCBITaxon:", b"skos:closeMatch"),
    b"biolink:broad_match": (b"NCBITaxon:", b"skos:broadMatch"),
}
ORDINAL = 14809149
TAXON = b"Granulicella_C sp009914315"
SUBJECT = b"GTDB:s__Granulicella_C_sp009914315"
CURRENT = b"GTDB:s__Edaphobacter_sp009914315"
OBJECT = b"NCBITaxon:2602070"
ACC = b"RS_GCF_009914315.1"
PHY = "639873f0ee21927fb7102ebb340be7b5b5e3604d54111ad4eaf63e3475c3e844"
EXCL = (
    "pr410-task106-scheduling-260-20261211/exclusions-735.txt",
    "6de3d58af69f05a3e752b4ba8790c0c65f86f29e99dc1d9894c5a6eb6b507b26",
)
CENSUS = (
    "task106-census-240-20261211/handoff/exact-731.tsv",
    "fd157f0568685fa371d8661693f306f2c31a1d54d4b629e3b0092f43df3dc72a",
)
GUARDS = (
    "metatraits-generating-input-20261209/full.json",
    "4e94d6225b688833acd908df301bbd97dbc999f4abe6a6ade307d0534308c789",
)
GTDB = (
    "gtdb-ncbi-mapping-replay-20261210/full-final.json",
    "c3add64d12ef95e1630ebdc1dc8e793ffe82e9cd34f149a332349d2a04ecd566",
)
BASE = "1408e7099d039026d7611c240938d8e177753406"


def file_pin(path, expected):
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    require(actual == expected, "Changed file " + str(path))
    return actual


def header_row(path, starts, expected_hash=None):
    rows = []
    with path.open("rb") as f:
        header = next(f).decode().rstrip("\n").split("\t")
        for line_no, raw in enumerate(f, 2):
            if raw.startswith(starts) and (expected_hash is None or sha(raw) == expected_hash):
                rows.append(
                    (
                        line_no,
                        raw,
                        dict(zip(header, raw.decode().rstrip("\n").split("\t"), strict=True)),
                    )
                )
    (one,) = rows
    return one


def screen(root, returns, out, physical):
    skip = pinned(root / EXCL[0], EXCL[1]).splitlines()
    ledger = pinned(root / CENSUS[0], CENSUS[1]).splitlines()
    require(
        len(set(skip)) == len(skip) == 735
        and str(ORDINAL).encode() not in skip
        and len(ledger) == 731
        and all(r.split(b"\t", 1)[0] in skip for r in ledger),
        "Census or holds differ",
    )
    needles = [
        str(ORDINAL),
        physical["occurrence_id"],
        physical["row_sha256"],
        SUBJECT.decode(),
        ACC.decode(),
    ]
    names = re.compile(
        r"reserv|screen|intake|handoff|nominat|assign|eligib|checkpoint|dispatch|candidate|comparator|queue|public.*return|public.*final|schedul|hold|operator|pending|local-check|ready|case-|task[0-9]|selection|roster",
        re.I,
    )
    files = []
    for d in (root, returns):
        found = subprocess.check_output(
            [
                "rg",
                "--files",
                "-uu",
                "-0",
                "-g",
                "!.git",
                "-g",
                "!.venv",
                "-g",
                "!**/pytest*",
                "-g",
                "!**/gates-*",
                str(d),
            ]
        )
        files.extend(
            p
            for path in found.split(b"\0")
            if path
            and (p := Path(path.decode())).suffix.lower()
            in {".md", ".txt", ".tsv", ".json", ".jsonl"}
            and (names.search(p.name) or any(x in str(p) for x in needles))
            and not p.is_relative_to(out)
            and p.stat().st_size <= 12_000_000
        )
    matches = []
    for p in files:
        body = p.read_bytes()
        if any(x.encode() in body or x in str(p) for x in needles):
            matches.append(str(p))
    require(not matches, f"Review possible pre-existing case matches: {matches}")
    return {
        "roots": [str(root), str(returns)],
        "local_administrative_files": len(files),
        "matches": matches,
        "screened_tokens": needles,
        "cutoff_census": CENSUS,
        "exclusions": EXCL,
        "scope": "Ignored and hidden local administrative filenames, up to 12 MB each. Live coordinator occupancy requires its own check.",
    }


def control(args):
    root, kg, out = args.root, args.kg, args.out
    (physical,) = json.loads(pinned(out / "physical-pilot.json", PHY))["rows"]
    require(
        physical["ordinal"] == ORDINAL
        and physical["eligible"]
        and all(
            physical[k] is False
            for k in ("already_observed", "frozen_overlap", "historical_overlap")
        ),
        "Pilot physical scope differs",
    )
    guard = json.loads(pinned(root / GUARDS[0], GUARDS[1]))
    native = json.loads(pinned(root / GTDB[0], GTDB[1]))["protected_input_hashes"]
    producer = guard["producers"]["metatraits_gtdb"]
    require(
        guard["git_revision"] == BASE
        and guard["raw_sidecar_digests_signed_by_run_receipt"] is False,
        "Producer version scope differs",
    )
    archived = subprocess.check_output(
        [
            "git",
            "-C",
            str(kg),
            "show",
            BASE + ":kg_microbe/transform_utils/metatraits_gtdb/metatraits_gtdb.py",
        ]
    )
    require(
        sha(archived) == producer["runtime_module_sha256"]
        and b"_load_canonical_ncbi_mappings" in archived,
        "Historical mapping code differs",
    )
    config = subprocess.check_output(["git", "-C", str(kg), "show", BASE + ":download.yaml"])
    label = b"# Microbial trait data from MetaTraits organized by GTDB taxonomy (R220)\n"
    require(config.count(label) == 1, "Ambiguous or absent MetaTraits R220 source label")
    species_entry = config.split(label, 1)[1].split(b"\n-\n", 2)[1]
    require(
        b"\n  local_name: gtdb_species_summary.jsonl.gz\n  tag: metatraits_gtdb" in species_entry,
        "Archived R220 label does not introduce the expected species member",
    )
    release = kg / "data/merged/20260929"
    manifest = json.loads(pinned(release / "manifest.json", MANIFEST))
    require(manifest["provenance"]["commit"] == "1408e7099-dirty", "Different September run")
    pilot_start = (
        b"\t".join([SUBJECT, b"biolink:close_match", OBJECT, b"skos:closeMatch", SOURCE]) + b"\t"
    )
    relnum, raw_rel, relrow = header_row(release / MEMBER, pilot_start, physical["row_sha256"])
    producer_path = kg / "data/transformed/metatraits_gtdb/edges.tsv"
    file_pin(producer_path, producer["members"]["edges.tsv"]["sha256"])
    pnum, raw_prod, prow = header_row(producer_path, pilot_start)
    require(
        relnum - 1 == ORDINAL and not relrow["publications"] and not prow["publications"],
        "Pilot paper or ordinal mismatch",
    )
    canonical_path = kg / "data/transformed/gtdb/edges.tsv"
    canonical_digest = file_pin(
        canonical_path, "c1df2471e5482cbf42bba2b765610dc83c237f5756263b4e1372c732fd976dc1"
    )
    cnum, canonical, crow = header_row(
        canonical_path,
        b"\t".join([CURRENT, b"biolink:close_match", OBJECT, b"skos:closeMatch", b"infores:gtdb"])
        + b"\t",
    )
    require(
        crow["knowledge_level"] == prow["knowledge_level"] == "prediction",
        "Canonical prediction scope differs",
    )
    raw = kg / "data/raw"
    tax_path = raw / "gtdb/bac120_taxonomy.tsv"
    file_pin(tax_path, native["bac120_taxonomy.tsv"])
    with tax_path.open("rb") as f:
        (tax,) = [(i, r) for i, r in enumerate(f, 1) if r.startswith(ACC + b"\t")]
    metadata_path = raw / "gtdb/bac120_metadata.tsv.gz"
    file_pin(metadata_path, native["gtdb/bac120_metadata.tsv.gz"])
    with gzip.open(metadata_path, "rb") as f:
        header = next(f).rstrip(b"\n").split(b"\t")
        ((mnum, mrow),) = ((i, r) for i, r in enumerate(f, 2) if r.startswith(ACC + b"\t"))
    names = (
        "accession",
        "gtdb_taxonomy",
        "ncbi_taxid",
        "ncbi_organism_name",
        "ncbi_isolation_source",
        "ncbi_assembly_name",
    )
    values = mrow.rstrip(b"\n").split(b"\t")
    projected = {n: values[header.index(n.encode())].decode() for n in names}
    require(
        tax[1].decode().rstrip("\n").split("\t")[1] == projected["gtdb_taxonomy"]
        and projected["gtdb_taxonomy"].split(";")[-1].replace(" ", "_") == CURRENT.decode()[5:]
        and projected["ncbi_taxid"] == OBJECT.decode().split(":")[1]
        and projected["ncbi_isolation_source"] == "wood decay material",
        "Assembly identity disagrees",
    )
    traits = raw / producer["rank_files"]["species"]["name"]
    file_pin(traits, producer["rank_files"]["species"]["sha256"])
    pattern = re.compile(rb'"tax_name"\s*:\s*"' + re.escape(TAXON) + rb'"')
    with gzip.open(traits, "rb") as f:
        ((raw_index, raw_digest),) = ((i, sha(r)) for i, r in enumerate(f, 1) if pattern.search(r))
    data = {
        "identity": {k: physical[k] for k in ("ordinal", "occurrence_id", "row_sha256")},
        "meta_species_name": TAXON.decode(),
        "meta_species_jsonl_line": raw_index,
        "meta_species_row_sha256": raw_digest,
        "meta_species_member_sha256": producer["rank_files"]["species"]["sha256"],
        "meta_configured_taxonomy": "GTDB R220",
        "native_metadata": {
            "line": mnum,
            "row_sha256": sha(mrow),
            "fields": projected,
            "member_sha256": native["gtdb/bac120_metadata.tsv.gz"],
        },
        "native_taxonomy": {
            "line": tax[0],
            "row_sha256": sha(tax[1]),
            "member_sha256": native["bac120_taxonomy.tsv"],
        },
        "release": {"line": relnum, "manifest": MANIFEST, "member": MEMBER_SHA},
        "producer": {
            "line": pnum,
            "row_sha256": sha(raw_prod),
            "member": producer["members"]["edges.tsv"]["sha256"],
        },
        "canonical_gtdb": {"line": cnum, "row_sha256": sha(canonical), "member": canonical_digest},
        "archived_transform": {
            "git_revision": BASE,
            "module_sha256": sha(archived),
            "release_reported_dirty": True,
        },
        "edge_publications": relrow["publications"],
        "producer_publications": prow["publications"],
    }
    return data, {
        "RELEASE.tsv": raw_rel,
        "PRODUCER.tsv": raw_prod,
        "CANONICAL-GTDB.tsv": canonical,
        "TAXONOMY.tsv": tax[1],
        "SOURCE-IDENTITY.json": encode(data),
    }


def population(args, pilot):
    scope_dir = args.root / "selected-review-scope-v1"
    scope = json.loads(pinned(scope_dir / "selected-scope-manifest.json", SCOPE))
    bits = []
    for part in scope["partitions"]:
        piece = zlib.decompress(pinned(scope_dir / part["file"], part["sha256"]))
        require(sha(piece) == part["bitmap_sha256"], "Changed eligibility bits")
        bits.append(piece)
    enrolled = {
        int(r[0]): r[3].decode()
        for line in pinned(args.root / CENSUS[0], CENSUS[1]).splitlines()
        if (r := line.split(b"\t"))
    }
    counters = {}
    correspondence = []
    for label, path, pin in (
        ("release", args.kg / "data/merged/20260929" / MEMBER, MEMBER_SHA),
        (
            "producer",
            args.kg / "data/transformed/metatraits_gtdb/edges.tsv",
            pilot["producer"]["member"],
        ),
    ):
        predicates, roles, refs, source_roles, seen = (
            Counter(),
            Counter(),
            Counter(),
            Counter(),
            Counter(),
        )
        identities = Counter()
        total = 0
        observed_control = False
        control_line = pilot[label]["line"]
        control_digest = (
            pilot["identity"]["row_sha256"]
            if label == "release"
            else pilot["producer"]["row_sha256"]
        )
        digest = hashlib.sha256()
        with path.open("rb") as f:
            header = next(f)
            digest.update(header)
            pub = header.rstrip(b"\n").split(b"\t").index(b"publications")
            for n, line in enumerate(f, 1):
                digest.update(line)
                if b"\tinfores:gtdb-metatraits\t" not in line:
                    continue
                fields = line.rstrip(b"\n").split(b"\t")
                if fields[4] != SOURCE:
                    continue
                if label == "release":
                    p = (n - 1) // 20000
                    offset = n - scope["partitions"][p]["first"]
                    if not bits[p][offset // 8] & (1 << (offset % 8)):
                        continue
                total += 1
                predicate = fields[1]
                predicates[predicate.decode()] += 1
                if label == "release" and n in enrolled:
                    seen[enrolled[n]] += 1
                if predicate not in ROUTES:
                    continue
                prefix, relation = ROUTES[predicate]
                require(
                    fields[0].startswith(b"GTDB:")
                    and fields[2].startswith(prefix)
                    and fields[3] == relation,
                    "Unexpected taxonomy/namespace route",
                )
                roles[
                    " | ".join(
                        i.decode() for i in (predicate, prefix, relation, fields[5], fields[6])
                    )
                ] += 1
                cites = fields[pub]
                refs[cites.decode()] += 1
                if n + 1 == control_line:
                    require(sha(line) == control_digest, f"Changed {label} control row")
                    observed_control = True
                if label == "release":
                    for col in (
                        "publications",
                        "source_citation",
                        "source_citation_base64",
                        "go_reference_context",
                    ):
                        pos = header.rstrip(b"\n").split(b"\t").index(col.encode())
                        if fields[pos]:
                            source_roles[col] += 1
                    if n in enrolled:
                        seen[enrolled[n] + "/identity"] += 1
                identities[tuple(fields[:7]) + (cites,)] += 1
        require(observed_control, f"Population missed {label} taxonomy control")
        require(
            digest.hexdigest() == pin and total == 3417267, "Source population or member differs"
        )
        counters[label] = {
            "eligible_or_produced": total,
            "by_predicate": predicates,
            "identity_edges": sum(roles.values()),
            "identity_only_route_counts": roles,
            "identity_only_publications": refs,
            "identity_only_populated_source_fields": source_roles,
            "census": seen,
        }
        correspondence.append(identities)
    require(
        correspondence[0] == correspondence[1]
        and counters["release"]["by_predicate"] == counters["producer"]["by_predicate"],
        "Release and producer taxonomy/namespace rows disagree",
    )
    return counters


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kg", "returns", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    mode.add_argument("--screen-out", type=Path)
    args = cli.parse_args()
    for name in ("neutral", "operator"):
        (args.out / name).mkdir(mode=0o700, exist_ok=True)
    if args.screen_out:
        (physical,) = json.loads(pinned(args.out / "physical-pilot.json", PHY))["rows"]
        result = screen(args.root, args.returns, args.out, physical)
        save_once(args.screen_out, encode(result))
    elif args.pilot:
        pilot, neutral = control(args)
        for name, body in neutral.items():
            save_once(args.out / "neutral" / name, body)
        save_once(args.out / "operator" / "pilot.json", encode(pilot))
    else:
        data = pinned(
            args.verified_pilot, "8d9f145ebc1cc8bd88ee9164fb64ea68278ca5d20a01ee46aab5924b609c15b3"
        )
        private_readback(args.verified_pilot, data)
        private_readback(args.out / "neutral" / "SOURCE-IDENTITY.json", data)
        save_once(
            args.out / "operator" / "population.json",
            encode(population(args, json.loads(data))),
        )


if __name__ == "__main__":
    main()
