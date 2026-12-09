"""Reopen one September cell-shape source for the version 2 successor to #396, 2026-12-09.

Run in the historical KG Python environment with the detached release checkout, original
input/output members, and prior private proofs. Persist a new, provisional six-axis receipt.
"""

import argparse
import copy
import csv
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, require

DOCS = Path(__file__).resolve().parents[2] / "docs/reviews"
DELTA = "19c582e9b757618c740c8259c1b9faa2c2b3b18ef330752d10bae92ba1207cad"
PRIOR = "b5bcbacecae56715268ccd57d205bb3fcc4163b0a38afa73354d96feb9e96a82"
BUILD = "e4b17c1e363b905b83cfd3109418daa9808cd2507dee5fef48d5c2361c252cff"
ATTEMPT = Path("data/issue1224-quarantine-20260929.xjuS9H/production-rebuild/attempt-5cenu5jq")
ROUTING = "mappings/bacdive_phenotype_routing.tsv"
ALIASES = "mappings/canonical/metpo_alias_mappings.tsv"


def checked(path, expected):
    data = path.read_bytes()
    require(digest(data) == expected, f"Unexpected bytes for {path.name}")
    return data


def compose(prior, delta):
    old = prior["packet"]
    require(
        delta["ordinal"] == old["ordinal"] == 3341761
        and delta["occurrence_id"] == old["occurrence_id"]
        and delta["status"] == old["status"] == "provisional_evidence_preparation"
        and set(delta["assessment_updates"]) == {"source_fidelity"}
        and old["assessments"]["source_fidelity"]["category"] == "NOT_ASSESSABLE"
        and delta["assessment_updates"]["source_fidelity"]["category"] == "SUPPORTED"
        and delta["version"] == 2,
        "Unexpected assessment transition",
    )
    result = copy.deepcopy(old)
    result["version"] = delta["version"]
    result["assessments"].update(copy.deepcopy(delta["assessment_updates"]))
    return result


def native_shape(code_dir, code, raw_dir, table_pins, raw_record, scratch):
    """Run the historical shape extractor and provenance writer without starting other traits."""
    for name in (ROUTING, ALIASES):
        checked(code_dir / name, code[name]["sha256"])
    for name in ("metpo_sheet.tsv", "metpo-properties.tsv"):
        (scratch / name).write_bytes(checked(raw_dir / name, table_pins[name]["sha256"]))

    # Require the entire recorded KG Python package before any of it is imported.
    for name, item in code.items():
        if name.startswith("kg_microbe/") and name.endswith(".py"):
            checked(code_dir / name, item["sha256"])
    os.environ["KG_MICROBE_METPO_TEMPLATE_DIR"] = str(scratch)
    sys.path.insert(0, str(code_dir))
    from kg_microbe.transform_utils.bacdive import bacdive
    from kg_microbe.transform_utils.bacdive.emission import StrainProvenanceWriter

    # The original constructor also opens unrelated taxonomy and assay inputs. Initialize
    # only its native base schema, knowledge source and lookup state used by the shape route.
    transform = bacdive.BacDiveTransform.__new__(bacdive.BacDiveTransform)
    bacdive.Transform.__init__(transform, bacdive.BACDIVE, scratch, scratch)
    transform.edge_header += [
        "value",
        "unit",
        bacdive.PUBLICATIONS_COLUMN,
        bacdive.ORIGINAL_OBJECT_COLUMN,
    ]
    transform.knowledge_source = "infores:bacdive"
    transform.bacdive_metpo_mappings = bacdive.load_metpo_mappings("bacdive keyword synonym")
    transform.bacdive_metpo_tree = bacdive._build_metpo_tree()
    (route,) = [
        r
        for r in transform._load_phenotype_routing(code_dir / ROUTING)
        if r["bacdive_field"] == "cell_shape"
    ]
    parent = transform.bacdive_metpo_tree[route["metpo_parent_id"]]
    require(
        parent.bacdive_json_paths == [route["bacdive_json_path"]]
        and route["bacdive_json_path"] == "Morphology.cell morphology.cell shape",
        "Unexpected native extraction path",
    )
    cell = raw_record["Morphology"]["cell morphology"]
    strain_id = str(raw_record["General"]["BacDive-ID"])
    # Pass only the authenticated structured shape field to the original transform method.
    projection = {"Morphology": {"cell morphology": {"cell shape": cell["cell shape"]}}}
    edge_stream, node_stream = io.StringIO(), io.StringIO()
    edge_writer = StrainProvenanceWriter(
        csv.writer(edge_stream, delimiter="\t"),
        knowledge_source=transform.knowledge_source,
        ks_column_index=transform.edge_header.index("primary_knowledge_source"),
        publications_column_index=transform.edge_header.index("publications"),
    )
    transform._process_phenotype_by_metpo_parent(
        projection,
        parent.iri,
        transform._strain_curie(strain_id),
        strain_id,
        csv.writer(node_stream, delimiter="\t"),
        edge_writer,
    )
    (row,) = csv.reader(io.StringIO(edge_stream.getvalue()), delimiter="\t")
    require(len(row) <= len(transform.edge_header), "Unmapped emitted column")
    fields = dict(
        zip(
            transform.edge_header, row + [""] * (len(transform.edge_header) - len(row)), strict=True
        )
    )
    paths = {}
    for name, module in tuple(sys.modules.items()):
        if name == "kg_microbe" or name.startswith("kg_microbe."):
            path = Path(module.__file__).resolve()
            relative = str(path.relative_to(code_dir))
            pin = code[relative]["sha256"]
            checked(path, pin)
            paths[relative] = pin
    return fields, paths, route


def compare_member(path, member, ordinal, expected_row, emitted):
    """Compare the native row under the actual archived header; check all bytes of the member."""
    hasher = hashlib.sha256()
    found = False
    with path.open("rb") as stream:
        header = stream.readline()
        columns = header.rstrip(b"\r\n").decode().split("\t")
        require(
            len(columns) == len(set(columns)) and emitted.keys() <= set(columns),
            "Emission fields missing in member schema",
        )
        hasher.update(header)
        for i, line in enumerate(stream, 1):
            hasher.update(line)
            if i == ordinal:
                end = line[len(line.rstrip(b"\r\n")) :]
                rebuilt = "\t".join(emitted.get(k, "") for k in columns).encode() + end
                require(
                    rebuilt == line and digest(rebuilt) == expected_row,
                    "Archived row or native field projection differs",
                )
                found = True
    require(found and hasher.hexdigest() == member, "Wrong graph member or missing ordinal")
    return {
        "ordinal": ordinal,
        "columns": len(columns),
        "sha256": expected_row,
        "member_sha256": member,
    }


def verify(kg, code_dir, private):
    delta = yaml.safe_load(checked(DOCS / "acidobacterium-161-cell-shape-3341761-v2.yaml", DELTA))
    require(
        delta["previous_private_readback_sha256"] == PRIOR
        and delta["september_build_readback_sha256"] == BUILD,
        "Unexpected parent proof",
    )
    prior = json.loads(
        checked(private / "acidobacterium-3341761-primary/provisional-six-axis.json", PRIOR)
    )
    previous = yaml.safe_load(
        checked(DOCS / delta["previous_packet"], prior["authored_packet_sha256"])
    )
    require(
        previous == prior["packet"]
        and delta["previous_packet_sha256"] == prior["authored_packet_sha256"],
        "Previous authored assessment differs",
    )
    packet = compose(prior, delta)
    build = json.loads(checked(private / "historical-bacdive-build-input/whole-file.json", BUILD))
    require(
        build["phase"] == "full"
        and build["full_retained_member_pairs_rehashed"] is True
        and build["raw_file"]["sha256"] == prior["raw_sha256"] == RAW_SHA
        and build["release_manifest_sha256"] == prior["release_manifest_sha256"]
        and build["admitted_bacdive_members"]["source_finalization.json"]["sha256"]
        == prior["producer_finalization_sha256"]
        and build["release_members"]["merged-kg_edges.tsv"]["sha256"]
        == prior["edge_member_sha256"],
        "Different production source or release",
    )

    def snapshot(name):
        pin = build["archived_inputs"][f"{ATTEMPT.name}/{name}"]["sha256"]
        return json.loads(checked(kg / ATTEMPT / name, pin))

    native_run = snapshot("run-receipt.json")
    require(
        Path(native_run["runtime_before"]["runtime"]["executable"]).resolve()
        == Path(sys.executable).resolve(),
        "Run with the historical KG Python",
    )
    code = snapshot("code-before.json")
    raw_before = snapshot("raw-before.json")["scientific"]
    require(
        raw_before == snapshot("raw-after.json")["scientific"]
        and raw_before["bacdive_strains.json"]["sha256"] == RAW_SHA,
        "Changed guarded inputs",
    )
    (raw,) = [r for i, r in iter_records(kg / "data/raw/bacdive_strains.json") if i == 178]
    obs = prior["field_observation"]
    cell = raw["Morphology"]["cell morphology"]
    (link,) = obs["reference_links"]
    require(
        raw["General"]["BacDive-ID"] == 131
        and cell["cell shape"] == obs["raw_shape"]
        and cell["@ref"] == raw["Reference"][3]["@id"] == link["raw_reference_id"]
        and raw["Reference"][3]["doi/url"] == packet["evidence"]["field_cited"]["doi"],
        "Different raw field or reference",
    )
    with TemporaryDirectory() as temp:
        fields, paths, route = native_shape(
            code_dir.resolve(), code, kg / "data/raw", raw_before, raw, Path(temp)
        )
    producer = compare_member(
        kg / "data/transformed/bacdive/edges.tsv",
        build["admitted_bacdive_members"]["edges.tsv"]["sha256"],
        prior["producer_row"],
        prior["producer_row_sha256"],
        fields,
    )
    release = compare_member(
        kg / "data/merged/20260929/merged-kg_edges.tsv",
        prior["edge_member_sha256"],
        packet["ordinal"],
        prior["release_row_sha256"],
        fields,
    )
    return dict(
        packet=packet,
        previous_readback_sha256=PRIOR,
        assessment_delta_sha256=DELTA,
        historical_build_readback_sha256=BUILD,
        historical_revision=build["git_revision"],
        raw_sha256=RAW_SHA,
        field_observation=obs,
        mapped_route=route,
        emitted_fields=fields,
        producer=producer,
        release=release,
        kg_module_sha256=paths,
        mapping_file_sha256={key: code[key]["sha256"] for key in (ROUTING, ALIASES)},
        template_sha256={
            key: raw_before[key]["sha256"] for key in ("metpo_sheet.tsv", "metpo-properties.tsv")
        },
        historical_file_open_event_attested=build["operating_system_file_open_event_attested"],
        unique_historical_emitter_attested=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("kg", "code-dir", "private", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    blob = encoded(verify(args.kg, args.code_dir, args.private))
    save_once(args.output, blob)
    checked(args.output, digest(blob))
    print(digest(blob))
