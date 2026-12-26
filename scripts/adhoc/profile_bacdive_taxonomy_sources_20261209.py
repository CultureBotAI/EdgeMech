"""Bind the eligible strain-to-NCBITaxon family to retained taxonomy fields for #354, 2026-12-09.

Using pinned release and producer TSVs, selected scope, raw download and catalog,
write private ordinal and per-record provenance plus count-only summary. No paper decisions.
"""

import argparse
import gzip
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_taxonomy_owner_links_20261209 import assess, bibliographic_source
from check_bacdive_shape_keywords_20261209 import require
from kg_microbe_curation.identity import occurrence_id
from link_bacdive_cell_shape_citations_20261209 import (
    CATALOG,
    FINALIZER,
    FINGERPRINT,
    PREFIX,
    RAW_SHA,
    RELEASE,
    SCOPE,
    VERIFIER,
    checked,
    digest,
    encoded,
    is_eligible,
    iter_records,
    masks,
    save_once,
)
from pilot_bacdive_taxonomic_classification_owner_20261209 import ORDINAL, verified_catalog

TARGET = re.compile(rb"NCBITaxon:([1-9][0-9]*)")
SUBJECT = b"kgmicrobe.strain:"
MEMBER = "merged-kg_edges.tsv"


def tsv_rows(path, pin, select, prefix, ordinal=None):
    """Project only selected rows from the same byte stream used to authenticate the whole file."""
    with path.open("rb") as stream:
        line = stream.readline()
        sha = hashlib.sha256(line)
        header = line.rstrip(b"\r\n").split(b"\t")
        if header[: len(prefix)] != prefix:
            raise ValueError("Unexpected TSV columns")
        for n, line in enumerate(stream, 1):
            sha.update(line)
            if (ordinal is None or n == ordinal) and select(line):
                yield header, n, line, line.rstrip(b"\r\n").split(b"\t")
        if sha.hexdigest() != pin:
            raise ValueError(f"Unexpected source bytes: {path.name}")


def edge_candidate(raw):
    return raw.startswith(SUBJECT) and b"\tNCBITaxon:" in raw


def release_rows(kg, manifest, private, schema, ordinal):
    sha = manifest["members"][MEMBER]["sha256"]
    eligible = masks(private / "selected-review-scope-v1", sha)
    rows = []
    excluded = 0
    columns = None
    for hdr, n, raw, cells in tsv_rows(
        kg / "data/merged/20260929" / MEMBER,
        sha,
        edge_candidate,
        [b"subject", b"predicate", b"object"],
        ordinal,
    ):
        if len(cells) != len(hdr):
            raise ValueError("Release row width")
        target = TARGET.fullmatch(cells[2])
        if target is None:
            continue
        if not is_eligible(eligible, n):
            excluded += 1
            continue
        if columns is None:
            columns = [hdr.index(c) for c in schema]
        direct = PREFIX.fullmatch(cells[0])
        row_sha = digest(raw)
        rows.append(
            dict(
                ordinal=n,
                occurrence_id=occurrence_id(
                    manifest_sha256=RELEASE,
                    member=MEMBER,
                    member_sha256=sha,
                    row_number=n,
                    row_sha256=row_sha,
                ),
                release_row_sha256=row_sha,
                target=target[1].decode(),
                bacdive_id=int(direct[1]) if direct else None,
                predicate=cells[1].decode(),
                relation=cells[3].decode(),
                source=cells[4].decode(),
                projection=b"\t".join(cells[i] for i in columns),
            )
        )
    return rows, excluded


def compressed(lines):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=3) as handle:
        for row in lines:
            handle.write(
                json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
                + b"\n"
            )
    return buf.getvalue()


def main(kg, private, out, phase):
    ordinal = ORDINAL if phase == "canary" else None
    release_dir = kg / "data/merged/20260929"
    producer_dir = kg / "data/transformed/bacdive"
    release = json.loads(checked(release_dir / "manifest.json", RELEASE))
    final = json.loads(checked(producer_dir / "source_finalization.json", FINALIZER))
    fingerprint = json.loads(checked(producer_dir / "source_fingerprint.json", FINGERPRINT))
    require(fingerprint["code"] == final["producer_code"]["fingerprint"], "Producer code mismatch")
    for pair in release["provenance"]["configured_source_markers"]["bacdive"].split():
        source, short = pair.split("=")
        full = fingerprint["schema"]["digest"] if source == "schema" else fingerprint[source]
        require(full.startswith(short), "Producer marker mismatch")
    producer_path = producer_dir / "edges.tsv"
    with producer_path.open("rb") as first:
        schema = first.readline().rstrip(b"\r\n").split(b"\t")
    rows, excluded = release_rows(kg, release, private, schema, ordinal)
    if ordinal and [r["ordinal"] for r in rows] != [ordinal]:
        raise ValueError("Canary outside cohort or excluded")
    projections = {r["projection"] for r in rows}
    prod = defaultdict(list)
    edge_pin = final["members"]["edges.tsv"]["sha256"]
    for hdr, n, raw, cells in tsv_rows(producer_path, edge_pin, edge_candidate, schema):
        if len(hdr) != len(schema) or len(cells) != len(hdr):
            raise ValueError("Producer schema differs")
        key = raw.rstrip(b"\r\n")
        if key in projections:
            prod[key].append(dict(ordinal=n, sha256=digest(raw)))
    targets = {r["target"] for r in rows}
    nodes = defaultdict(list)
    node_pin = release["members"]["merged-kg_nodes.tsv"]["sha256"]
    for hdr, n, raw, cells in tsv_rows(
        release_dir / "merged-kg_nodes.tsv",
        node_pin,
        lambda b: b.startswith(b"NCBITaxon:"),
        [b"id", b"category", b"name"],
    ):
        curie = cells[0].decode()[10:]
        if curie in targets:
            nodes[curie].append(
                dict(
                    ordinal=n,
                    sha256=digest(raw),
                    category=cells[1].decode(),
                    name=cells[2].decode(),
                )
            )
    direct = {r["bacdive_id"] for r in rows} - {None}
    verified = json.loads(checked(private / "doi-full-readback-v2.json", VERIFIER))
    require(
        (verified["raw_sha256"], verified["catalog_sha256"]) == (RAW_SHA, CATALOG),
        "Wrong catalog authority",
    )
    sources, by_strain = {}, defaultdict(list)
    with verified_catalog(private / "doi-full.sqlite", CATALOG) as db:
        catalog_strains = db.execute(
            "SELECT record_index,bacdive_id FROM records ORDER BY record_index"
        )
        for (i, raw), (stored_i, stored_id) in zip(
            iter_records(kg / "data/raw/bacdive_strains.json"), catalog_strains, strict=True
        ):
            bid = raw["General"]["BacDive-ID"]
            require((i, bid) == (stored_i, stored_id), "Raw and catalog identities disagree")
            if bid in direct:
                by_strain[bid].append(i)
                sources[i] = bibliographic_source(raw, i, db)
    states, levels, multiplicities, fields, roles = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    distinct = defaultdict(set)

    def occurrences():
        for row in rows:
            projection = row.pop("projection")
            indices = by_strain.get(row["bacdive_id"], [])
            record = sources[indices[0]] if len(indices) == 1 else None
            node = nodes.get(row["target"], [])
            producer = prod.get(projection, [])
            result = assess(row, producer, node, record, indices)
            states[result["disposition"]] += 1
            if result["release_producer_raw_bound"]:
                n, s = len(result["matching_numeric_indices"]), len(result["exact_species_indices"])
                multiplicities[f"numeric_{min(n, 2)}_name_{min(s, 2)}"] += 1
                if n == 1:
                    levels[str(result["numeric_levels"][0])] += 1
                inventory = record["record_doi_inventory"]
                for role in {x["role"] for x in inventory}:
                    roles[role] += 1
                if any(x["doi"] == "10.1099/ijsem.0.004332" for x in inventory):
                    roles["registry_anywhere"] += 1
            for owner in ("name_owner_identifiers", "numeric_owner_identifiers"):
                for kind, keys in result[owner].items():
                    if keys:
                        fields[owner + "." + kind] += 1
                        distinct[owner + "." + kind].update(keys)
            yield dict(
                **row,
                producer_projection_sha256=digest(projection),
                producer=producer,
                release_nodes=node,
                raw_record_indices=indices,
                **result,
            )

    occurrence_bytes = compressed(occurrences())
    source_bytes = compressed(sources.values())
    summary = dict(
        phase=phase,
        ordinal=ordinal,
        release_manifest_sha256=RELEASE,
        release_edge_sha256=release["members"][MEMBER]["sha256"],
        release_node_sha256=node_pin,
        selected_scope_sha256=SCOPE,
        producer_finalization_sha256=FINALIZER,
        producer_fingerprint_sha256=FINGERPRINT,
        producer_edge_sha256=edge_pin,
        raw_sha256=RAW_SHA,
        catalog_sha256=CATALOG,
        catalog_readback_sha256=VERIFIER,
        eligible=len(rows),
        excluded=excluded,
        unique_direct_bacdive_ids=len(direct),
        retained_source_records=len(sources),
        dispositions=dict(states),
        unique_numeric_matching_levels=dict(levels),
        joint_field_multiplicities_capped_at_two=dict(multiplicities),
        source_bound_occurrences_by_context_doi_role=dict(roles),
        qualified_identifier_occurrences=dict(fields),
        qualified_distinct_identifiers={k: len(v) for k, v in distinct.items()},
        occurrence_stream_sha256=digest(occurrence_bytes),
        raw_projection_stream_sha256=digest(source_bytes),
        generating_raw_version_certified=False,
        scientific_review_credit=0,
        production_credit=0,
    )
    for name, data in [
        ("occurrences.jsonl.gz", occurrence_bytes),
        ("raw-taxonomy.jsonl.gz", source_bytes),
        ("summary.json", encoded(summary)),
    ]:
        save_once(out / name, data)
        checked(out / name, digest(data))
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ["kg", "private", "out"]:
        cli.add_argument("--" + name, required=True, type=Path)
    cli.add_argument("--phase", required=True, choices=["canary", "full"])
    args = cli.parse_args()
    print(json.dumps(main(args.kg, args.private, args.out, args.phase), sort_keys=True))
