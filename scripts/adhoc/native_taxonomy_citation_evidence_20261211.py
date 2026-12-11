"""Attach native taxonomy and separate contextual citation roles (EdgeMech #321, 2026-12-11).

Input is one checksum-bound public case with its physical census receipt and complete
delivered file manifest. Emit case-local catalogue roles and the attributed reader limits.
"""

import json
import re

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import digest, encoded, triple

SCHEMA = "native-taxonomy-contextual-bibliography-append/v1"
MEMBERS = {"ARCHIVED-TRANSFORM.txt", "BACDIVE-TAXON-CONTEXT.txt", "CORROBORATING-BACDIVE-CITATIONS.json",
           "NATIVE-EDGE.txt", "NATIVE-NODES.txt", "NODE-HEADER.tsv", "PRODUCER-HEADER.tsv", "PRODUCER-NODES.txt",
           "PRODUCER.txt", "RELEASE-CITATIONS.json", "RELEASE-HEADER.tsv", "RELEASE-NODES.txt", "RELEASE.tsv",
           "SOURCE-LOCATORS.md"}


def numbered(data):
    lines = []
    for row in data.splitlines(keepends=True):
        pos, sep, body = row.partition(b":")
        require(sep and re.fullmatch(rb"[1-9][0-9]*", pos) and body, "Missing retained physical position")
        lines.append(body)
    return b"".join(lines)


def delivered(case, read):
    files = {name: read(name) for name in MEMBERS}
    manifest = read("neutral_manifest")
    pairs = sorted(tuple(line.split("  ", 1)) for line in manifest.decode().splitlines())
    require(pairs == sorted((digest(blob), "neutral/" + name) for name, blob in files.items())
            and case["neutral_manifest_sha256"] == digest(manifest), "Different neutral file manifest")
    handoff = read("case_manifest")
    require(case["case_handoff_sha256"] == digest(handoff)
            and (digest(manifest), "NEUTRAL.sha256") in [tuple(line.split("  ", 1)) for line in handoff.decode().splitlines()],
            "Enclosing source manifest differs")
    size = sum(map(len, files.values()))
    scope = case["actual_source_delivery"]
    prep = case["source_extent_by_reader"]["preparation-worker-01"]
    require(encoded([scope["direct_cat_results"], scope["whole_exact_file_comparisons"], scope["source_truncations"],
                     scope["external_source_targets_accessed"], scope["additional_positive_sources"]])
            == encoded([len(files), len(files), 0, 0, 0])
            and re.search(rf"\b{size} source bytes\.$", scope["scope"])
            and scope["source_recovery_required"] is False and scope["article_abstract_pdf_image_read"] is False
            and prep["all_exact"] is True and encoded([prep["whole_files"], prep["source_bytes"]]) == encoded([len(files), size]),
            "Public source delivery differs from retained files")
    return files


def contextual(citations, context, public, taxon):
    record, = citations["records"]
    base = record["record_pointer"]
    source_id = citations["bacdive_id"]
    taxid = context["NCBI tax id"]
    require(re.fullmatch(r"/(?:0|[1-9][0-9]*)", base)
            and type(source_id) is int and source_id > 0 and encoded(source_id) == encoded(context["BacDive-ID"])
            == encoded(public["corroborating_BacDive_record"]) and type(taxid["NCBI tax id"]) is int
            and taxon == "NCBITaxon:" + str(taxid["NCBI tax id"]) and taxid["Matching level"] == "species",
            "Contextual record or species-level TaxID differs")
    owner, = [v["reference_id"] for v in record["record_internal_field_reference_links"]
              if v["owner_pointer"] == base + "/General" and v["ref_pointer"] == base + "/General/@ref"]
    mentions = record["doi_occurrences"]
    patterns = {"reference_doi": r"/Reference/(?:0|[1-9][0-9]*)/doi~1url", "record_doi": r"/General/doi",
                "bibliography_doi": r"/External links/literature(?:/(?:0|[1-9][0-9]*))?/DOI"}
    pointers = set()
    for item in mentions:
        role = item["role"]
        ptr = item["pointer"]
        require(role in patterns and re.fullmatch(re.escape(base) + patterns[role], ptr)
                and ptr not in pointers and item["raw_doi"].lower() == item["normalized_doi"],
                "Contextual DOI item, role or record differs")
        pointers.add(ptr)
        if role == "reference_doi":
            require(item["reference_pointer"] == ptr.rsplit("/", 1)[0]
                    and re.fullmatch(r"[1-9][0-9]*", item["reference_id"]), "Numbered source identity differs")
    names = {"numbered": "reference_doi", "bibliography": "bibliography_doi", "record_version": "record_doi"}
    counts = {k: sum(v["role"] == r for v in mentions) for k, r in names.items()}
    owned, = [v for v in mentions if v["role"] == "reference_doi" and v["reference_id"] == owner]
    article = owned["normalized_doi"]
    designated_ref, = [v for key, v in public.items() if key.endswith("_reference_id")]
    designated_doi, = [v for key, v in public.items() if key.endswith("_DOI")]
    require(encoded(counts) == encoded(public["record_DOI_occurrences"]) and type(designated_ref) is int
            and str(designated_ref) == owner and article == designated_doi
            and any(v["normalized_doi"] == article and v["role"] == "bibliography_doi" for v in mentions),
            "Single contextual article or source-role accounting differs")
    return {"corroborating_record": source_id, "source_pointer": base, "record_doi_counts": counts,
            "record_doi_occurrences": mentions, "general_section_reference": owner, "contextual_article_doi": article,
            "general_section_reference_scope": "BacDive General section", "taxon_match_level": taxid["Matching level"]}


def evidence(public, report, ident, read):
    case = public["case"]
    runtime = json.loads(read("public_runtime"))
    terminal = runtime["terminal"]
    require(encoded(triple(runtime["physical_identity"])) == encoded(ident)
            and encoded(case["physical_release_line"]) == encoded(ident[0] + 1)
            and case["scientific_terminal"] == "COMPLETE" and terminal["native_task_complete_observed"] is True
            and terminal["native_final_saved_and_matches_actual_final"] is True
            and encoded([terminal["root_outer_exit_code"], terminal["events_turn_completed"], terminal["events_turn_failed"]])
            == encoded([0, 1, 0])
            and all(encoded(runtime[k]) == encoded(case[k]) for k in (
                "original", "status", "assessment_scope",
                "outer_exit_code", "native_completion_utc", "ordinary_completion_delta", "artifact_pins",
                "independent_result", "source_roles", "source_extent_by_reader", "source_limits", "actual_source_delivery",
                "source_artifact_readback", "independent_runtime_readback")), "Public return or physical runtime differs")
    files = delivered(case, read)
    release, = read_tsv(files["RELEASE-HEADER.tsv"] + files["RELEASE.tsv"])
    producer, = read_tsv(files["PRODUCER-HEADER.tsv"] + numbered(files["PRODUCER.txt"]))
    native, = read_tsv(numbered(files["NATIVE-EDGE.txt"]))
    nodes = read_tsv(numbered(files["NATIVE-NODES.txt"]))
    merged = read_tsv(files["NODE-HEADER.tsv"] + numbered(files["RELEASE-NODES.txt"]))
    role = case["source_roles"]
    sid, tid = release["subject"], release["object"]
    require(files["RELEASE.tsv"] == read("release_line") and digest(files["RELEASE.tsv"]) == ident[2]
            and files["RELEASE-CITATIONS.json"] == encoded(report)
            and report["record_resolution"] == "no_explicit_locator"
            and report["strains"] == report["release_locators"] == report["unresolved_release_inputs"] == []
            and all(release[k] == v for k, v in producer.items())
            and role["released_relation"] == " ".join(release[k] for k in ("subject", "predicate", "object"))
            and release["publications"] == role["release_and_producer_publications"] == ""
            and sid == native["subject"] and tid == native["object"] and release["predicate"] == "biolink:subclass_of"
            and release["relation"] == "rdfs:subClassOf" and native["predicate"] == "biolink:" + role["native_relation"]
            == "biolink:in_taxon" and native["relation"] == "gold:" + role["native_qualifier"] == "gold:organism_v2.ncbi_taxonomy_id"
            and release["primary_knowledge_source"] == native["primary_knowledge_source"] == role["primary_source"] == "infores:gold"
            and role["GOLD_publication_cell_filled_from_BacDive"] is False and role["M1_or_operator_notes_in_assessor_inputs"] is False,
            "Originating native relation, released statement or publication attribution differs")
    left, = [v for v in nodes if v["id"] == sid]
    require(left["category"] == "biolink:" + role["native_subject_type"] == "biolink:IndividualOrganism" and left["xref"] == tid
            and sorted((v["id"], v["category"]) for v in merged) == sorted((i, "biolink:OrganismTaxon") for i in (sid, tid)),
            "Native and released endpoint identities differ")
    excerpt = json.loads(b"{" + files["BACDIVE-TAXON-CONTEXT.txt"].strip().removesuffix(b",") + b"}")
    citations = contextual(json.loads(files["CORROBORATING-BACDIVE-CITATIONS.json"]), excerpt, role, tid)
    citations.update(primary_source=role["primary_source"], native_predicate=native["predicate"], native_field=native["relation"],
                     release_predicate=release["predicate"], release_publications=release["publications"],
                     producer_publications=producer["publications"], direct_article_dois=[])
    extent = case["source_extent_by_reader"]
    prep = extent["preparation_operator_paper"]
    canonical = read("paper_record")
    record = json.loads(canonical)
    work_ids = [v[4:] for v in record["identifiers"] if v.startswith("doi:")]
    require(work_ids == [citations["contextual_article_doi"]] and record["kind"] == "pdf"
            and record["object_sha256"] == prep["source_object_sha256"]
            and type(record["size_bytes"]) is int and encoded(record["size_bytes"]) == encoded(prep["source_object_bytes"]),
            "Registered paper identity, object hash or size differs")
    require(all(prep[k] is False for k in ("whole_column_or_page", "rendered_page", "abstract", "whole_article", "in_assessor_inputs"))
            and all(type(prep[k]) is int and prep[k] > 0 for k in ("physical_page", "printed_page", "matched_text_lines", "source_object_bytes"))
            and role["operator_paper_access_separate_from_assessor"] is True and role["extra_PDF_or_model_added"] is False
            and prep["source_object_sha256"] in files["SOURCE-LOCATORS.md"].decode()
            and citations["contextual_article_doi"] in files["SOURCE-LOCATORS.md"].decode(), "Operator paper attribution differs")
    reading = {"by_reader": extent, "assessor_delivery": case["actual_source_delivery"], "source_limits": case["source_limits"],
               "contextual_paper_record_sha256": digest(canonical)}
    return citations, {"source": case["source_artifact_readback"], "runtime": case["independent_runtime_readback"]}, reading
