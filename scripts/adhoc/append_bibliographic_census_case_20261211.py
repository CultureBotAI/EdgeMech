"""Append one ordinary bibliographic report to dated physical and authored case indexes.

2026-12-11. Supply a private JSON manifest plus its independently recorded SHA-256.
Run --pilot, reopen the case report and pilot, then --verified-pilot with that file.
The numbered-reference route accepts an authenticated native field and reference
excerpt. The direct-observation route additionally requires a unique field-owned DOI,
a predecessor case/work map, and the authenticated literal DOI ledger. The LPSN
route checks a citation-free accession item separately from enclosing taxon metadata.
"""

import argparse
import gzip
import json
import os
import re
from functools import partial
from pathlib import Path

from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from append_task105_citation_indexes_20261211 import physical_roles
from append_task106_citation_indexes_20261211 import source_table
from assay_catalogue_citation_evidence_20261211 import evidence as assay_evidence
from bacdive_occurrence_doi_identities_20261210 import (
    DOI_CENSUS,
    PMID_DISPOSITIONS,
    SOURCE_INDEX,
    attach_identities,
    load_identities,
    load_source_index,
)
from collection_excerpt_citation_evidence_20261211 import SCHEMA as COLLECTION_EXCERPT_SCHEMA
from collection_excerpt_citation_evidence_20261211 import evidence as collection_excerpt_evidence
from collection_excerpt_citation_evidence_20261211 import (
    public_identity as collection_excerpt_identity,
)
from compendium_bibliography_evidence_20261211 import SCHEMA as COMPENDIUM_SCHEMA
from compendium_bibliography_evidence_20261211 import evidence as compendium_evidence
from compiled_row_citation_evidence_20261211 import SCHEMA as COMPILED_ROW_SCHEMA
from compiled_row_citation_evidence_20261211 import evidence as compiled_row_evidence
from compiled_row_citation_evidence_20261211 import identity as compiled_row_identity
from deposit_field_citation_evidence_20261211 import ORDINARY_SCHEMA as ORDINARY_DEPOSIT_SCHEMA
from deposit_field_citation_evidence_20261211 import SCHEMA as DEPOSIT_SCHEMA
from deposit_field_citation_evidence_20261211 import evidence as deposit_evidence
from deposit_field_citation_evidence_20261211 import ordinary_identity as ordinary_deposit_identity
from entry_field_citation_evidence_20261211 import SCHEMA as ENTRY_SCHEMA
from entry_field_citation_evidence_20261211 import entry_evidence
from gtdb_catalogue_citation_evidence_20261211 import SCHEMA as GTDB_SCHEMA
from gtdb_catalogue_citation_evidence_20261211 import evidence as gtdb_evidence
from gtdb_catalogue_citation_evidence_20261211 import public_identity as gtdb_identity
from join_task103_citation_reports_727_20261211 import (
    checked,
    compact_tsv,
    digest,
    doi_literals,
    encoded,
    open_lookup,
    publish,
    raw_mentions,
    release_evidence,
    role_summary,
    triple,
)
from lpsn_publication_citation_evidence_20261211 import SCHEMA as LPSN_PUBLICATION_SCHEMA
from lpsn_publication_citation_evidence_20261211 import STATUS as LPSN_PUBLICATION_STATUS
from lpsn_publication_citation_evidence_20261211 import evidence as publication_evidence
from metatraits_taxon_citation_evidence_20261211 import SCHEMA as METATRAITS_TAXON_SCHEMA
from metatraits_taxon_citation_evidence_20261211 import evidence as metatraits_taxon_evidence
from native_taxonomy_citation_evidence_20261211 import SCHEMA as NATIVE_TAXONOMY_SCHEMA
from native_taxonomy_citation_evidence_20261211 import evidence as native_taxonomy_evidence
from numbered_observation_citation_update_20261211 import (
    archived_shape_evidence,
    direct_successor,
    observation_evidence,
    panel_evidence,
)
from rhea_record_citation_evidence_20261211 import SCHEMA as RHEA_SCHEMA
from rhea_record_citation_evidence_20261211 import case_identity as rhea_identity
from rhea_record_citation_evidence_20261211 import rhea_evidence

DIRECT_SCHEMA = "direct-observation-census-append/v1"
LPSN_SCHEMA = "lpsn-accession-census-append/v1"
PRIOR_SCHEMA = "prior-observation-census-append/v1"
ASSAY_SCHEMA = "assay-catalogue-census-append/v1"
CATALOGUE_READERS = {COMPENDIUM_SCHEMA: compendium_evidence, COMPILED_ROW_SCHEMA: compiled_row_evidence, COLLECTION_EXCERPT_SCHEMA: collection_excerpt_evidence,
                     NATIVE_TAXONOMY_SCHEMA: native_taxonomy_evidence,
                     METATRAITS_TAXON_SCHEMA: metatraits_taxon_evidence,
                     GTDB_SCHEMA: gtdb_evidence, ASSAY_SCHEMA: assay_evidence, DEPOSIT_SCHEMA: deposit_evidence,
                     ORDINARY_DEPOSIT_SCHEMA: partial(deposit_evidence, ordinary=True), LPSN_PUBLICATION_SCHEMA: publication_evidence}
CATALOGUE_SCHEMAS = tuple(CATALOGUE_READERS)


def local(root, name):
    require(not Path(name).is_absolute(), "Relative path required")
    path = (root / name).resolve()
    path.relative_to(root)
    return path


def pinned(root, entry):
    return checked(local(root, entry["path"]), entry["sha256"])


def select(node, route):
    for key in route:
        node = node[key]
    return node


def authored_enrollment(data, size):
    lines = data.decode().splitlines()
    identities = {tuple(line.split("\t")) for line in lines}
    require(len(lines) == len(identities) == size, "Authored enrollment row count differs")
    return identities


def field_evidence(doc, root, report, ident):
    files = doc["files"]
    native = json.loads(pinned(root, files["native_field"]))
    mapping = json.loads(pinned(root, files["field_map"]))
    cfg = doc["native"]
    ((field, reference_item, field_doi),) = mapping["field_to_reference_item_and_doi"]
    (strain,) = report["strains"]
    (record,) = strain["records"]
    require(
        mapping["field_status"] == "unique_reference_items"
        and mapping["record_identity"] == "unique_record"
        and mapping["field_pointers"] == [field]
        and select(native, cfg["field_pointer"]) == field
        and triple(mapping) == ident
        and native["bacdive_id"] == strain["bacdive_id"] == mapping["bacdive_id"]
        and record["record_pointer"] == f"/{native['source_array_index']}",
        "Field projection or physical identity differs",
    )
    owner_id = select(native, cfg["owner_reference_id"])
    refs = select(native, cfg["numbered_items"])
    (owner,) = (ref for ref in refs if ref["id"] == owner_id)
    prefix = record["record_pointer"] + "/Reference/"
    require(reference_item == prefix + str(owner["index"]), "Immediate reference item differs")
    numbered_dois = [
        mention for mention in raw_mentions(report) if mention["role"] == "reference_doi"
    ]
    require(
        field_doi is None
        and mapping["direct_dois"] == []
        and not list(doi_literals(owner["literal"]))
        and not any(
            mention["reference_pointer"] == reference_item
            or str(mention["reference_id"]) == str(owner_id)
            for mention in numbered_dois
        ),
        "A direct DOI requires separate binding-ledger reconciliation",
    )
    outputs = {
        "field_pointer": field,
        "immediate_reference_item": reference_item,
        "immediate_reference_id": owner_id,
        "immediate_literal": owner["literal"],
        "direct_article_dois": [],
    }
    if "contextual_bibliography" in files:
        biblio = json.loads(pinned(root, files["contextual_bibliography"]))
        pointer = biblio["pointer"] + "/DOI"
        (context,) = (r for r in refs if r["id"] == cfg["contextual_reference_id"])
        context_item = prefix + str(context["index"])
        doi = biblio["doi"]
        require(
            context_item != reference_item
            and context["id"] != owner_id
            and doi == context["literal"]
            and doi in {v[3] for v in doi_literals(doi)}
            and any(
                mention["reference_pointer"] == context_item
                and str(mention["reference_id"]) == str(context["id"])
                and mention["pointer"] == context_item + "/doi~1url"
                and mention["normalized_doi"] == doi
                for mention in numbered_dois
            )
            and any(
                mention["role"] == "bibliography_doi"
                and mention["pointer"] == pointer
                and mention["normalized_doi"] == doi
                for mention in raw_mentions(report)
            ),
            "Separate reference and bibliography DOI evidence differs",
        )
        outputs["contextual_numbered_reference"] = dict(
            item=context_item, id=context["id"], doi=doi
        )
        outputs["contextual_bibliography"] = dict(pointer=pointer, doi=doi, pmid=biblio["pmid"])
    return outputs


def uncited_molecule(row, native):
    (field,) = row["source_fields"]
    pointer = field["pointer"]
    position = re.fullmatch(r"/molecules/(0|[1-9][0-9]*)/identifier", pointer)
    require(
        position is not None
        and field["extra_fields"] == []
        and field["item_citation_extent"] == "no_citation_field",
        "Expected a citation-free native molecule identifier",
    )
    molecule = native["molecules"][int(position[1])]
    require(
        set(molecule) == set(native["identifier_item_fields"]) == {"database", "identifier", "kind"}
        and molecule["identifier"] == row["accession"]
        and molecule["database"] == "insdc-nucleotide",
        "Native accession or immediate citation-field set differs",
    )
    return pointer, molecule


def lpsn_accession_evidence(files, root, report, ident, roles):
    """Bind an archived identifier and its enclosing taxon to their own citation roles."""

    def read(name):
        return pinned(root, files[name])

    trace = json.loads(gzip.decompress(read("native_trace")))
    occurrence = json.loads(read("native_occurrence"))
    (row,) = trace["rows"]
    native = json.loads(read("native_field"))
    source_id = row["source_id"]
    owner = trace["records"][source_id]
    require(
        triple(row) == ident
        and encoded(row) == encoded(occurrence["row"])
        and encoded(owner) == encoded(occurrence["archived_owner"])
        and owner["extent"] == "verified"
        and type(native["id"]) is int
        and str(native["id"]) == source_id
        and row["source_status"] == "unique_field"
        and report["record_resolution"] == "no_explicit_locator"
        and report["strains"] == []
        and report["release_locators"] == [],
        "Accession trace or ordinary locator scope differs",
    )
    pointer, molecule = uncited_molecule(row, native)
    (release,) = read_tsv(read("release_header") + read("release_line"))
    producer_bytes = read("producer_line")
    (producer,) = read_tsv(read("producer_header") + producer_bytes)
    ((_, producer_pin),) = row["producer_rows"]
    require(
        digest(producer_bytes) == producer_pin
        and all(release[key] == value for key, value in producer.items())
        and release["primary_knowledge_source"] == roles["primary_source"] == "infores:lpsn"
        and release["subject"] == "lpsn:" + source_id
        and release["object"] == "INSDC:" + row["accession"]
        and " ".join(release[k] for k in ("subject", "predicate", "object"))
        == roles["released_assertion"]
        and release["relation"] == roles["separate_relation"]
        and release["publications"]
        == row["release_publications"]
        == roles["release_publications"]
        == roles["producer_publications"]
        == "",
        "Archived producer, released source or publication field differs",
    )
    record = owner["taxon_record_fields"]
    article = roles["taxon_publication"]
    require(
        set(record) == {"publication_doi", "publication_pmid", "ijsem_list_doi"}
        and all(encoded(native[key]) == encoded(value) for key, value in record.items())
        and article["doi"] == record["publication_doi"]
        and type(article["pmid"]) is int
        and encoded(article["pmid"]) == encoded(record["publication_pmid"])
        and roles["notification_list_doi"] == record["ijsem_list_doi"]
        and roles["accession_field"]
        == (
            f"{pointer}; database={molecule['database']}; identifier={row['accession']}; kind={molecule['kind']}"
        ),
        "Public source roles differ from native accession or taxon record",
    )
    return dict(
        field_pointer=pointer,
        source_id=source_id,
        accession=row["accession"],
        item_field_names=sorted(molecule),
        direct_article_dois=[],
        release_publications=release["publications"],
        producer_publications=producer["publications"],
        taxon_publication=article,
        notification_list_doi=record["ijsem_list_doi"],
    )


def public_case_identity(case, doc):
    require(type(case["task"]) is int and case["task"] == doc["task"], "Public task number differs")
    ident = triple(case["identity"])
    outer_exit = select(case, doc.get("outer_exit_path", ["outer_exit_code"]))
    require(
        case["completed_ordinary_originals_this_intake"] == 1
        and type(outer_exit) is int
        and outer_exit == 0
        and case["disposition"].startswith("ACCEPTED_COMPLETED_")
        and (
            case["independent_source_disposition"].startswith("PASS_")
            or (
                doc["schema"] == LPSN_SCHEMA
                and case["independent_source_disposition"]
                == "BOUNDED_SOURCE_ARTIFACT_CORRESPONDENCE_PASS"
            )
        )
        and case["independent_runtime_disposition"].startswith("PASS_"),
        "Public ordinary completion or independent final differs",
    )
    return ident


def prior_case_identity(case, doc, root):
    """Consume the physical owner's sealed bridge from an ordinal-only public receipt."""
    files = doc["files"]
    contract = json.loads(pinned(root, files["enrollment_contract"]))
    runtime = json.loads(pinned(root, files["public_runtime"]))
    addendum = json.loads(pinned(root, files["public_addendum"]))
    corroboration = addendum[contract["corroboration_section"]]
    ident = triple(runtime["physical_identity"])
    require(
        contract["public_return_profile"] == "finite_prior"
        and type(contract["task"]) is int
        and contract["task"] == doc["task"]
        and contract["public_final_sha256"]
        == files["public_final"]["sha256"]
        == corroboration["existing_public_completion"]["sha256"]
        and contract["public_addendum_sha256"] == files["public_addendum"]["sha256"]
        and contract["physical_pilot_sha256"] == files["physical_pilot"]["sha256"]
        and type(case["original"]) is int
        and case["original"] == contract["ordinal"] == ident[0]
        and runtime["role"] == "authored"
        and case["visibility"] == "PUBLIC"
        and case["record_type"] == "explicitly_public_finite_ordinary_completion_disposition",
        "Prior public result or physical enrollment contract differs",
    )
    for key in ("ordinary_completion", "outer_execution", "native_completion", "exact_pins"):
        require(encoded(runtime[key]) == encoded(case[key]), "Public completion projection differs")
    completion = case["ordinary_completion"]
    exit_code = case["outer_execution"]["exit_code"]
    artifact_keys = (
        "assessment_sha256",
        "native_final_sha256",
        "accepted_source_review_sha256",
        "independent_native_output_linkage_review_sha256",
    )
    artifacts = {case["exact_pins"][k] for k in artifact_keys}
    require(
        completion["status"] == "COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS"
        and type(completion["finite_original_count"]) is int
        and completion["finite_original_count"] == 1
        and len(artifacts) == len(artifact_keys)
        and all(re.fullmatch(r"[0-9a-f]{64}", pin) for pin in artifacts)
        and completion["assessed_axes"] == 6
        and completion["required_detail_fields"] == 19
        and type(exit_code) is int
        and exit_code == 0
        and case["native_completion"]["saved_final_and_native_response_equal"] is True
        and encoded(runtime["source_extent_by_reader"])
        == encoded(case["source_access_and_limits"]),
        "Prior ordinary result or source extent differs",
    )
    return ident


def produce_pilot(root, census, doc, out):
    files = doc["files"]
    case = select(json.loads(pinned(root, files["public_final"])), doc["public_case_path"])
    prior = doc.get("schema") == PRIOR_SCHEMA
    if doc.get("schema") == ORDINARY_DEPOSIT_SCHEMA:
        ident = ordinary_deposit_identity(case, doc["task"])
    elif doc.get("schema") in (COMPILED_ROW_SCHEMA, COMPENDIUM_SCHEMA, NATIVE_TAXONOMY_SCHEMA):
        ident = compiled_row_identity(case, doc["task"])
    elif doc.get("schema") in (COLLECTION_EXCERPT_SCHEMA, METATRAITS_TAXON_SCHEMA):
        ident = collection_excerpt_identity(case, doc["task"])
    elif doc.get("schema") == LPSN_PUBLICATION_SCHEMA:
        ident = gtdb_identity(case, doc["task"], status=LPSN_PUBLICATION_STATUS)
    elif doc.get("schema") in (ASSAY_SCHEMA, DEPOSIT_SCHEMA):
        ident = gtdb_identity(case, doc["task"], status="SIX_AXIS_ORDINARY_ASSESSMENT_COMPLETE_WITH_RECORDED_SOURCE_LIMITS")
    elif doc.get("schema") == GTDB_SCHEMA:
        ident = gtdb_identity(case, doc["task"])
    elif doc.get("schema") in (RHEA_SCHEMA, ENTRY_SCHEMA):
        ident = rhea_identity(case, doc["task"], compact=doc["schema"] == ENTRY_SCHEMA)
    elif prior:
        ident = prior_case_identity(case, doc, root)
    else:
        ident = public_case_identity(case, doc)
    (physical,) = json.loads(pinned(root, files["physical_pilot"]))["rows"]
    require(
        ident == triple(physical)
        and physical["eligible"] is True
        and not any(
            physical[k] for k in ("already_observed", "historical_overlap", "frozen_overlap")
        ),
        "Public and physical identities or scope differ",
    )
    require(
        digest(pinned(root, files["release_line"])) == ident[2], "Raw physical release line differs"
    )
    with open_lookup(
        census,
        root / "selected-review-scope-v1",
        root / "doi-full.sqlite",
        root / "doi-full-readback-v2.json",
    ) as reader:
        report = reader.lookup(ident[0], ident[1])
        source, release_citations = release_evidence(reader, ident)
    if doc["schema"] == LPSN_SCHEMA:
        identity_inputs = ("doi_identities", "pmid_dispositions", "citation_source_index")
        require(
            tuple(files[k]["sha256"] for k in identity_inputs)
            == (DOI_CENSUS, PMID_DISPOSITIONS, SOURCE_INDEX),
            "Ordinary identity and availability input pins differ",
        )
        doi_path, pmid_path, source_path = (local(root, files[k]["path"]) for k in identity_inputs)
        attach_identities(
            report,
            *load_identities(doi_path, pmid_path),
            source_index=load_source_index(source_path),
        )
    data = encoded(report)
    require(
        triple(report) == ident
        and report["scope_disposition"] == "eligible"
        and pinned(root, files["prior_lookup"]) == data,
        "Ordinary report differs",
    )
    name = f"case-{ident[0]}.json"
    publish(out / name, data, allow_identical=True)
    entry = dict(
        ordinal=ident[0],
        occurrence_id=ident[1],
        row_sha256=ident[2],
        primary_knowledge_source=source,
        census_role="authored",
        report_group=f"task{doc['task']}_authored_addition",
        mode="verified_ordinary_lookup",
        report_path=str((out / name).relative_to(root)),
        report_sha256=digest(data),
        record_resolution=report["record_resolution"],
        release_literal_identifiers=release_citations,
        **role_summary(list(raw_mentions(report))),
    )
    if doc["schema"] in CATALOGUE_SCHEMAS:
        if doc["schema"] != LPSN_PUBLICATION_SCHEMA:
            require(not release_citations, "Catalogue release contains a literal publication identifier")
        evidence, public_roles, reading = CATALOGUE_READERS[doc["schema"]](
            case, report, ident, lambda key: pinned(root, files[key])
        )
        if doc["schema"] == LPSN_PUBLICATION_SCHEMA:
            (literal,) = release_citations
            require(literal["field"] == "object" and literal["kind"] == "doi"
                    and literal["literal"] == evidence["native_publication_doi"],
                    "Released DOI is outside the LPSN publication endpoint")
    elif doc["schema"] == ENTRY_SCHEMA:
        evidence, public_roles, reading = entry_evidence(
            case, report, ident, lambda key: pinned(root, files[key])
        )
    elif doc["schema"] == RHEA_SCHEMA:
        evidence, public_roles, reading = rhea_evidence(
            case, report, lambda key: pinned(root, files[key]),
            product_bibliography="same_item_bibliography" in files,
        )
    elif doc["schema"] in (DIRECT_SCHEMA, PRIOR_SCHEMA):
        native, selected, roles, producer = (
            pinned(root, files[name])
            for name in ("native_field", "selected_values", "citation_role_table", "producer_line")
        )
        if prior:
            evidence = archived_shape_evidence(report, ident, native, selected, roles, producer)
            public_roles = {"publication_scope": case["publication_scope"]}
        elif "panel_key" in files:
            (release,) = read_tsv(
                pinned(root, files["release_header"]) + pinned(root, files["release_line"])
            )
            evidence = panel_evidence(
                report,
                ident,
                json.loads(native),
                [json.loads(line) for line in selected.splitlines()],
                roles,
                producer,
                json.loads(pinned(root, files["panel_key"])),
                json.loads(pinned(root, files["indexed_article"])),
                release,
            )
            public_roles = {
                k: case["source_roles"][k]
                for k in (
                    "immediate_panel_reference",
                    "field_owned_paper_doi",
                    "record_bibliography_and_version",
                    "historical_generating_execution",
                )
            }
            require(
                public_roles["field_owned_paper_doi"].casefold()
                == evidence["direct_article_dois"][0]
                and public_roles["immediate_panel_reference"]
                == f"{evidence['immediate_reference_id']} at {evidence['immediate_reference_item']}"
                and case["source_roles"]["PMID"] == evidence["indexed_article_pmid"],
                "Public and reconstructed panel article differ",
            )
        else:
            evidence = observation_evidence(report, ident, native, selected, roles, producer)
            public_roles = case["source_roles"]
    elif doc["schema"] == LPSN_SCHEMA:
        public_roles = case["source_roles"]
        evidence = lpsn_accession_evidence(files, root, report, ident, public_roles)
    else:
        evidence = field_evidence(doc, root, report, ident)
        public_roles = case["source_roles"]
    if doc["schema"] not in (RHEA_SCHEMA, ENTRY_SCHEMA, *CATALOGUE_SCHEMAS):
        reading = case["source_access_and_limits"] if prior else case["source_extent_by_reader"]
    return dict(
        entry=entry,
        citation_roles=evidence,
        public_source_roles=public_roles,
        source_extent_by_reader=reading,
        public_final_sha256=files["public_final"]["sha256"],
        new_field_bindings=len(evidence["direct_article_dois"]),
        scientific_reviews_added_by_index=0,
    )


def run(args):
    root = args.root.resolve()
    spec = json.loads(checked(args.manifest, args.manifest_sha256))
    require(
        spec["schema"]
        in ("numbered-reference-census-append/v1", DIRECT_SCHEMA, LPSN_SCHEMA, PRIOR_SCHEMA, RHEA_SCHEMA, ENTRY_SCHEMA, *CATALOGUE_SCHEMAS),
        "Unknown manifest format",
    )
    out = local(root, spec["output_directory"])
    files = spec["files"]
    prior_dir = local(root, files["previous_seal"]["path"]).parent
    physical_dir = local(root, files["physical_seal"]["path"]).parent
    require(out not in (root, prior_dir, physical_dir), "Output must be a separate directory")
    members = dict(
        reversed(line.split("  ", 1))
        for line in pinned(root, files["physical_seal"]).decode().splitlines()
    )
    enrollment_inputs = [
        "physical_pilot",
        "public_final",
        "release_line",
        "exact_enrollment",
        "authored_enrollment",
    ]
    if spec["schema"] == PRIOR_SCHEMA:
        enrollment_inputs.extend(["public_runtime", "enrollment_contract", "public_addendum"])
    elif spec["schema"] in CATALOGUE_SCHEMAS:
        enrollment_inputs.append("public_runtime")
    for key in enrollment_inputs:
        relative = local(root, files[key]["path"]).relative_to(physical_dir)
        require(members.get(str(relative)) == files[key]["sha256"], "Physical manifest differs")
    out.mkdir(mode=0o700, exist_ok=True)
    pilot = produce_pilot(root, args.census, spec, out)
    if args.verified_pilot is None:
        publish(out / "pilot.json", encoded(pilot), allow_identical=True)
        return
    require(args.verified_pilot.read_bytes() == encoded(pilot), "Persisted pilot differs")
    previous = {}
    for line in pinned(root, files["previous_seal"]).decode().splitlines():
        sha, name = line.split("  ", 1)
        require(name not in previous, "Duplicate predecessor member")
        previous[name] = checked(local(prior_dir, name), sha)
    n, a = spec["previous_physical"], spec["previous_authored"]
    old = json.loads(previous[f"index-{n}.json"])
    rows = [*old["originals"], pilot["entry"]]
    size, authored_size = n + 1, a + 1
    physical = physical_roles(pinned(root, files["exact_enrollment"]), size=size)
    require(
        len(rows) == size
        and {triple(r): r["census_role"] for r in rows} == physical
        and compact_tsv(rows[:-1]) == previous[f"index-{n}.tsv"],
        "Physical cohort or prefix differs",
    )
    entry = rows[-1]
    sha, name = entry["report_sha256"], Path(entry["report_path"]).name
    reports = previous[f"reports-{n}.sha256"] + f"{sha}  {entry['report_path']}\n".encode()
    auth_table = (
        previous[f"case-index-{a}.tsv"]
        + ("\t".join(map(str, (*triple(entry), f"Task{spec['task']}", name, sha))) + "\n").encode()
    )
    auth_rows = read_tsv(auth_table)
    authority = authored_enrollment(pinned(root, files["authored_enrollment"]), authored_size)
    require(
        len(auth_rows) == authored_size
        and {tuple(map(str, triple(r))) for r in auth_rows}
        == authority
        == {
            tuple(map(str, t))
            for t, v in physical.items()
            if v in {"authored", "authored_and_historical"}
        },
        "Authored cohort differs",
    )
    relative = []
    for line in previous[f"resolved-{a}-relative.sha256"].decode().splitlines():
        pin, path = line.split("  ", 1)
        previous_report = (prior_dir / path).resolve()
        previous_report.relative_to(root)
        relative.append(f"{pin}  {os.path.relpath(previous_report, out)}\n")
    auth_pins = ("".join(relative) + f"{sha}  {name}\n").encode()
    whole = indexed(root, rows, reports, "report_path", "report_sha256")
    authored = indexed(out, auth_rows, auth_pins, None, "sha256")
    counts = previous["direct-counts.tsv"]
    stats = old["direct_field_counts"]
    require(read_tsv(counts) == [stats], "Direct accounting boundary differs")
    direct_outputs = {"direct-counts.tsv": counts}
    if spec["schema"] in (DIRECT_SCHEMA, PRIOR_SCHEMA, ENTRY_SCHEMA):
        stats, direct_outputs = direct_successor(
            pilot,
            stats,
            lambda name: pinned(root, files[name]),
            spec["literal_overlay_order"],
            size,
            authority,
        )
    else:
        require(not pilot["citation_roles"]["direct_article_dois"], "Unexpected direct binding")
        if spec["schema"] in (LPSN_SCHEMA, RHEA_SCHEMA, *CATALOGUE_SCHEMAS):
            direct_outputs["case-to-work.tsv"] = previous["case-to-work.tsv"]
    index = dict(
        originals=rows,
        additions=[pilot],
        direct_field_counts=stats,
        input_manifest_sha256=args.manifest_sha256,
        scientific_reviews_added=0,
        **{f"all_{size}": whole, f"authored_{authored_size}": authored},
    )
    outputs = {
        f"index-{size}.json": encoded(index),
        f"index-{size}.tsv": compact_tsv(rows),
        f"reports-{size}.sha256": reports,
        f"case-index-{authored_size}.tsv": auth_table,
        f"resolved-{authored_size}-relative.sha256": auth_pins,
        **direct_outputs,
        f"sources-{size}.tsv": source_table(
            previous[f"sources-{n}.tsv"], rows, added_source=entry["primary_knowledge_source"]
        ),
    }
    for name, data in outputs.items():
        publish(out / name, data, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "census", "manifest"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--manifest-sha256", required=True)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--verified-pilot", type=Path)
    os.umask(0o077)
    run(cli.parse_args())
