"""Check a compendium row's bibliography against one received case (EdgeMech #321, 2026-12-11).

Consume a sealed public enrollment, its delivered neutral files and an operator registration.
Return the compendium reference, its distinct article locator and per-reader source scope.
"""

import csv
import io
import json
import re

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import digest, encoded, triple

SCHEMA = "compendium-bibliography-census-append/v1"
NEUTRAL = {"IDENTITY.json", "NATIVE-FIELDS.json", "PAPER-LOCATOR.md",
           "PRODUCER.tsv", "RELEASE.tsv", "SOURCE-PROVENANCE.json"}


def delivered_files(case, read):
    manifest = read("neutral_manifest")
    files = {name: read(name) for name in NEUTRAL}
    expected = sorted((digest(blob), "neutral/" + name) for name, blob in files.items())
    require(digest(manifest) == case["neutral_manifest_sha256"]
            and sorted(tuple(line.split("  ", 1)) for line in manifest.decode().splitlines()) == expected,
            "Neutral member or manifest differs from public receipt")
    delivery = case["actual_source_delivery"]
    names = []
    for group in delivery["groups"]:
        names.extend(group["files"])
        require(group["whole_exact"] is True and set(group["files"]) <= NEUTRAL
                and encoded(group["source_bytes"]) == encoded(sum(len(files[n]) for n in group["files"])),
                "Source group names, size or delivery differ")
    require(sorted(names) == sorted(NEUTRAL)
            and encoded([delivery["source_truncations"], delivery["additional_positive_sources"]]) == encoded([0, 0])
            and all(delivery[k] is False for k in ("source_recovery_required", "article_abstract_pdf_image_read",
                                                   "upstream_whole_tables_generator_model_authorities_read")),
            "Personal source coverage differs")
    return files


def compiled_reference(native, public_roles, provenance, release, locator):
    item, mapping, reference = (native[k] for k in ("compendium", "mapping", "reference"))
    row, env, bib = (node["fields"] for node in (item, mapping, reference))
    owner, doi, pmid = row["ref_id"], provenance["primary_work_doi"], provenance["primary_work_pmid"]
    require(isinstance(owner, str) and re.fullmatch(r"[1-9][0-9]*", owner)
            and owner == bib["ref_id"] == public_roles["compendium_ref_id"]
            and bib["ref_type"] == "doi" and bib["reference"] == "doi.org/" + doi
            and doi == public_roles["reference_table_DOI"] and re.fullmatch(r"10\.[0-9]{4,9}/[^\s]+", doi)
            and isinstance(pmid, str) and re.fullmatch(r"[1-9][0-9]*", pmid)
            and f"DOI {doi}, PMID {pmid}." in locator, "Compendium reference or paired paper locator differs")
    require(type(item["physical_line"]) is int and item["physical_line"] > 1
            and type(reference["physical_line"]) is int and reference["physical_line"] > 1
            and encoded([item["physical_line"], reference["physical_line"]]) ==
            encoded([public_roles["compendium_physical_line"], public_roles["reference_table_physical_line"]])
            and row["isolation_source"] == env["Type"] == public_roles["compendium_isolation_source"]
            and release["subject"] in [s.strip() for s in env["ENVO_ids"].split(",")]
            and row["tax_id"] == row["species_tax_id"] and release["object"] == "NCBITaxon:" + row["species_tax_id"]
            and release["predicate"] == "biolink:location_of"
            and " ".join(release[k] for k in ("subject", "predicate", "object")) == public_roles["released_relation"],
            "Compendium row, mapping or physical statement differs")
    return dict(compendium_row=item["physical_line"], compendium_row_sha256=item["row_sha256"],
                mapping_row=mapping["physical_line"], mapping_row_sha256=mapping["row_sha256"],
                reference_table=reference["file"], reference_table_row=reference["physical_line"],
                reference_row_sha256=reference["row_sha256"], compendium_reference_id=owner,
                compendium_row_bibliography_doi=doi, paper_locator_pmid=pmid)


def check_bibliography(data, reference):
    require(digest(data) == reference["file_sha256"], "Reference table digest differs")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8", errors="surrogateescape"), newline=""))
    matching = [(reader.line_num, row) for row in reader if row["ref_id"] == reference["fields"]["ref_id"]]
    ((line, fields),) = matching
    require(encoded(line) == encoded(reference["physical_line"]) and fields == reference["fields"]
            and digest(data.splitlines(keepends=True)[line - 1]) == reference["row_sha256"],
            "Reference value, position or row digest differs")


def check_runtime(case, runtime, ident):
    terminal = runtime["terminal"]
    require(encoded(triple(runtime["physical_identity"])) == encoded(ident)
            and encoded((case["original"], case["occurrence"], case["release_row_sha256"])) == encoded(ident)
            and case["scientific_terminal"] == "COMPLETE" and terminal["native_task_complete_observed"] is True
            and terminal["same_native_session_and_turn"] is True
            and encoded([terminal["turn_completed_count"], terminal["turn_failed_count"], terminal["outer_exit_code"]])
            == encoded([1, 0, 0])
            and all(encoded(runtime[k]) == encoded(case[k]) for k in (
                "original", "status", "assessment_scope", "native_completion_utc", "outer_exit_code",
                "ordinary_completion_delta", "independent_result", "source_roles", "source_extent_by_reader",
                "actual_source_delivery", "source_artifact_readback", "independent_runtime_readback", "source_limits"))
            and encoded(case["physical_release_line"]) == encoded(ident[0] + 1),
            "Public runtime, physical enrollment or reading extent differs")


def evidence(public, report, ident, read):
    case = public["case"]
    check_runtime(case, json.loads(read("public_runtime")), ident)
    files = delivered_files(case, read)
    (release,) = read_tsv(files["RELEASE.tsv"])
    (producer,) = read_tsv(files["PRODUCER.tsv"])
    provenance = json.loads(files["SOURCE-PROVENANCE.json"])
    role = case["source_roles"]
    require(triple(json.loads(files["IDENTITY.json"])) == ident
            and files["RELEASE.tsv"].split(b"\n", 1)[1] == read("release_line")
            and digest(files["PRODUCER.tsv"].split(b"\n", 1)[1]) == provenance["producer_row_sha256"]
            and all(release[k] == value for k, value in producer.items())
            and release["primary_knowledge_source"] == role["primary_source"] == "infores:madin_etal"
            and release["publications"] == producer["publications"] == role["release_and_producer_publications"] == ""
            and report["record_resolution"] == "no_explicit_locator"
            and report["release_locators"] == report["strains"] == report["unresolved_release_inputs"] == []
            and provenance["historical_dirty_execution_verified"] is False
            and all(role[k] is False for k in ("retained_paper_locator_is_personal_reading",
                                                "M1_operator_notes_in_assessor_inputs", "extra_PDF_or_model_added")),
            "Released row, producer, ordinary lookup or source boundary differs")
    native = json.loads(files["NATIVE-FIELDS.json"])
    check_bibliography(read("bibliography_table"), native["reference"])
    citation = compiled_reference(native, role, provenance, release, files["PAPER-LOCATOR.md"].decode())
    (owner,) = (item["owner_record"] for item in public["operator_source_uptakes"]
                if encoded(item["owner_record"].get("original")) == encoded(ident[0]))
    source = owner["attributed_source_extent"]
    members = owner["source_members"]
    require(encoded(owner["task"]) == encoded(public["task"])
            and owner["status"] == "ADDITIVE_M1_OPERATOR_NOTE_REGISTERED"
            and len({m["name"] for m in members}) == len(members) == 3
            and source["primary_work_doi"] == citation["compendium_row_bibliography_doi"]
            and owner["actual_source197_extent"]["article_or_abstract_opened"] is False
            and owner["frozen_scientific_boundary"]["M1_reading_inherited_by_preparer_or_assessor"] is False,
            "Registered operator case, work or reading attribution differs")
    for member in members:
        data = read(member["name"])
        require(digest(data) == member["sha256"] and encoded(len(data)) == encoded(member["bytes"]),
                "Registered operator supplement member differs")
    citation.update(primary_source=role["primary_source"], release_publications=release["publications"],
                    producer_publications=producer["publications"], direct_article_dois=[],
                    ordinary_bacdive_lookup=report["record_resolution"])
    reading = dict(by_reader=case["source_extent_by_reader"], assessor_delivery=case["actual_source_delivery"],
                   M1_attributed_work=source, M5_operator_extent=owner["actual_source197_extent"])
    return citation, dict(source=case["source_artifact_readback"], runtime=case["independent_runtime_readback"],
                          M1_supplement_registered_utc=owner["registered_utc"]), reading
