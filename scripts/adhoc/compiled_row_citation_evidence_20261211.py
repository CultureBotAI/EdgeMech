"""Check compiled catalogue and contextual citation roles for a December 11 census append.

Inputs are authenticated release, producer, catalogue, public-return and M1
reading records. Return positions, bibliographic identifiers and reader extents.
"""

import json
import re
from urllib.parse import urlsplit

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import digest, encoded, triple

SCHEMA = "compiled-row-catalogue-census-append/v1"
NEUTRAL = ("RELEASE.tsv", "PRODUCER.tsv", "ENDPOINTS.tsv", "BACTOTRAITS-CELL.json",
           "IDENTITY-CROSSWALK.json", "PROPERTY-COLUMN.json", "LOCAL-SOURCE-SCOPE.md")


def identity(public, task):
    case = public["case"]
    require(type(task) is int and encoded(public["task"]) == encoded(task)
            and type(case["original"]) is int and case["original"] > 0
            and case["status"] == "ACCEPTED_ORDINARY_COMPLETION_WITH_SOURCE_LIMITS"
            and case["scientific_terminal"] == "COMPLETE"
            and case["independent_result"] == "SOURCE_ARTIFACT_AND_RUNTIME_CHECKS_PASS_WITH_RECORDED_LIMITS"
            and encoded([case["outer_exit_code"], case["ordinary_completion_delta"],
                         case["assessment_scope"]["axes"], case["assessment_scope"]["required_details"]])
            == encoded([0, 1, 6, 19]), "Public terminal or identity differs")
    return case["original"], case["occurrence"], case["release_row_sha256"]


def delivery(case, blobs):
    access = case["actual_source_delivery"]
    sizes = list(map(len, blobs))
    require(encoded([access["text_originals_delivered_whole"], access["source_groups"],
                     access["source_bytes"], access["group_bytes"]]) ==
            encoded([len(NEUTRAL), len(NEUTRAL), sum(sizes), sizes])
            and access["group_sha256"] == [digest(data) for data in blobs]
            and access["exact_group_bytes_compared"] is True
            and all(access[k] is False for k in ("original_truncation_observed", "publication_body_read",
                                                 "abstract_text_read", "rendered_page_read", "assembly_analysis")),
            "Assessor source groups or access differ")


def contextual_parents(field, field_excerpt, reference_excerpt):
    items = json.loads(b"{" + field_excerpt + b"}")
    base = field["field"]
    require(base.startswith(f"/{field['record_index']}/") and list(items) == [base.rsplit("/", 1)[-1]],
            "BacDive field pointer differs from the selected excerpt")
    sources = json.loads(b"[" + reference_excerpt.rstrip().removesuffix(b",") + b"]")
    output = []
    required = {"@id", "doi/url", "authors"}
    for item, source, owner in zip(next(iter(items.values())), sources, field["entries"], strict=True):
        ref = source["@id"]
        pointer = owner["reference_locator"]
        require(type(ref) is int and ref > 0 and encoded([ref, ref]) ==
                encoded([item["@ref"], owner["reference"]]) and required <= set(source) <= required | {"catalogue"}
                and re.fullmatch(rf"/{field['record_index']}/Reference/(?:0|[1-9][0-9]*)", pointer)
                and source["doi/url"].startswith(("https://www.dsmz.de/collection/catalogue/",
                                                   "https://jcm.brc.riken.jp/")),
                "Contextual BacDive numbered item or catalogue source differs")
        output.append({"reference": ref, "pointer": pointer, "url": source["doi/url"],
                       "attribution": source["authors"]})
    require(output and len({x["pointer"] for x in output}) == len(output)
            and len({x["reference"] for x in output}) == len(output), "Repeated catalogue parent")
    return output


def owner_record(public, ordinal, read):
    (owner,) = (r["owner_record"] for r in public["operator_source_uptakes"]
                if encoded(r["owner_record"]["original"]) == encoded(ordinal))
    require(encoded(owner["task"]) == encoded(public["task"])
            and owner["preservation"]["operator_note_in_assessor_inputs"] is False
            and owner["actual_owner_access"]["source_notes_read_whole_by_current_owner"] is True
            and all(owner["actual_owner_access"][k] is False for k in (
                "underlying_article_or_abstract_opened_here", "assembly_record_or_sequence_opened_here")),
            "Independent operator scope differs")
    names = [member["name"] for member in owner["members"]]
    require(len(names) == len(set(names)) == 3, "Expected three distinct supplement members")
    blobs = {name: read(name) for name in names}
    require(sorted((m["name"], m["sha256"], encoded(m["bytes"])) for m in owner["members"])
            == sorted((name, digest(data), encoded(len(data))) for name, data in blobs.items()),
            "Operator supplement differs from its public registration")
    (note,) = (data for name, data in blobs.items() if name.endswith(".md"))
    texts = [data for name, data in blobs.items() if name.endswith(".txt")]
    (field,) = (data for data in texts if data.lstrip().startswith(b'"'))
    (references,) = (data for data in texts if data.lstrip().startswith(b"{"))
    return owner, note.decode(), field, references


def work_access(note, sources):
    atcc, article = sources
    match = re.fullmatch(r".+, printed page([1-9][0-9]*) Table([1-9][0-9]*) ([\w-]+ comparison column)",
                         article["source"])
    require(match is not None and atcc["source"].startswith("ATCC assembly summary for "),
            "Operator record lacks the two documented source extents")
    page, table, column = match.groups()
    links = [urlsplit(href) for href in re.findall(r"\[[^\]]+\]\((https://[^\s)]+)\)", note)]
    catalogue = [item for item in links if item.netloc == "genomes.atcc.org" and not item.query
                 and not item.fragment and re.fullmatch(r"/genomes/[a-f0-9]+", item.path)]
    papers = [item for item in links if item.netloc == "pmc.ncbi.nlm.nih.gov" and not item.query
              and item.fragment == f"page={page}" and re.fullmatch(r"/articles/PMC[1-9][0-9]*/pdf/", item.path)]
    require(len(catalogue) == len(papers) == 1 and f"Printed page {page}, Table {table}" in note
            and column.split()[0] in article["targeted_extent"], "Documented per-work source or extent differs")
    return {"ATCC:" + catalogue[0].path.rsplit("/", 1)[1]: "assembly summary",
            papers[0].path.split("/")[2]: f"printed page {page}, Table {table}, selected {column}"}


def evidence(public, report, ident, read):
    case = public["case"]
    runtime = json.loads(read("public_runtime"))
    require(type(runtime["physical_identity"]["ordinal"]) is int and triple(runtime["physical_identity"]) == ident
            and encoded(case["physical_release_line"]) == encoded(ident[0] + 1)
            and all(encoded(case[key]) == encoded(runtime[key]) for key in (
                "original", "status", "outer_exit_code", "independent_result", "native_completion_utc",
                "assessment_scope", "source_roles", "actual_source_delivery", "source_extent_by_reader",
                "source_artifact_readback", "independent_runtime_readback", "artifact_pins", "source_limits")),
            "Physical enrollment or projected public source return differs")
    files = {name: read(name) for name in NEUTRAL}
    delivery(case, list(files.values()))
    (release,) = read_tsv(files["RELEASE.tsv"])
    (producer,) = read_tsv(files["PRODUCER.tsv"])
    (_, physical_line) = files["RELEASE.tsv"].split(b"\n", 1)
    native_lookup = json.loads(read("native_lookup"))
    route = native_lookup.pop("bactotraits_native")
    require(encoded(native_lookup) == encoded(report) and report["record_resolution"] == "no_explicit_locator"
            and report["release_locators"] == report["strains"] == report["unresolved_release_inputs"] == []
            and route["disposition"] == "strain_and_property_bound" and route["field_status"] == "unchecked"
            and route["field_typed_keys"] == route["field_references"] == [],
            "Ordinary or compiled-row lookup differs")
    role = case["source_roles"]
    cell = json.loads(files["BACTOTRAITS-CELL.json"])
    cross = json.loads(files["IDENTITY-CROSSWALK.json"])
    prop = json.loads(files["PROPERTY-COLUMN.json"])
    source_id = route["candidate_bacdive_id"]
    (column,) = (x for x in cell["columns"] if encoded(x["column_1_based"]) == encoded(route["source_column_index"]))
    require(type(source_id) is int and source_id > 0 and type(route["native_line"]) is int
            and type(route["source_column_index"]) is int
            and physical_line == read("release_line") and digest(physical_line) == ident[2]
            and digest(files["PRODUCER.tsv"].split(b"\n", 1)[1]) == route["producer_row_sha256"]
            and all(release[key] == value for key, value in producer.items())
            and release["primary_knowledge_source"] == role["primary_source"] == "infores:bactotraits"
            and release["publications"] == role["release_and_producer_publications"] == producer["publications"] == ""
            and cell["row_sha256"] == route["native_row_sha256"]
            and all(route["inputs"]["file_sha256"][obj["file"]] == obj["file_sha256"] for obj in (cell, cross, prop))
            and encoded([cell["physical_line"], role["CSV_physical_line"], role["CSV_column_one_based"]])
            == encoded([route["native_line"], route["native_line"], route["source_column_index"]])
            and column["literal_header"] == role["CSV_literal_header"] == prop["fields"]["bactotraits related synonym"]
            == route["source_column"] and column["value"] == role["CSV_flag"] == route["source_value"]
            and release["object"] == prop["fields"]["ID"] == role["retained_property"]
            and release["subject"] == cross["fields"]["ncbitaxon_id"] == role["selected_taxon"]
            and cross["fields"]["bacdive_id"] == "bacdive:" + cell["bacdive_id"] == f"bacdive:{source_id}"
            and role["BacDive_crosswalk_role"] == "identity intermediate; not an immediate article citation"
            and role["M1_notes_in_assessor_positive_inputs"] is False,
            "Physical release, producer, native record, property or crosswalk differs")
    owner, note, field_excerpt, reference_excerpt = owner_record(public, ident[0], read)
    field = owner["m1_attributed_source_roles"]["bacdive_field"]
    (strain,) = route["strains"]
    (record,) = strain["records"]
    require(encoded([field["bacdive_id"], strain["bacdive_id"], field["record_index"]])
            == encoded([source_id, source_id, route["record_index"]])
            and record["record_pointer"] == f"/{field['record_index']}"
            and field["raw_file_sha256_reported"] == report["raw_bacdive_sha256"],
            "Contextual record identity differs")
    parents = contextual_parents(field, field_excerpt, reference_excerpt)
    mentions = [{k: item[k] for k in ("role", "normalized_doi", "pointer")} for item in record["doi_occurrences"]]
    work_reading = work_access(note, owner["m1_attributed_source_roles"]["assembly_reading"])
    roles = {"primary_source": release["primary_knowledge_source"], "release_publications": "",
             "producer_publications": "", "native_csv_line": cell["physical_line"],
             "native_column_one_based": column["column_1_based"], "bacdive_id": source_id,
             "bacdive_crosswalk_role": role["BacDive_crosswalk_role"], "bacdive_field": field["field"],
             "contextual_numbered_catalogue_sources": parents, "contextual_record_doi_mentions": mentions,
             "ordinary_lookup": report["record_resolution"], "direct_article_dois": []}
    reading = {"by_reader": case["source_extent_by_reader"], "assessor_delivery": case["actual_source_delivery"],
               "M1_work_access": work_reading,
               "M1_exact_reading_utc": owner["exact_m1_reading_utc"],
               "source_owner_access": owner["actual_owner_access"]}
    return roles, {"source": case["source_artifact_readback"], "runtime": case["independent_runtime_readback"],
                   "M1_supplement_registered_utc": owner["registered_at_utc"]}, reading
