"""Check Task119 catalogue citations for the public case-index append, 2026-12-11.

Read the enrolled release line, ordinary public return and ten supplied source
files. Return bibliographic roles, public receipts and attributed reading extent.
"""

import json
import re
from pathlib import Path

from append_task104_citation_indexes_20261211 import read_tsv, require
from join_task103_citation_reports_727_20261211 import PMID, digest, doi_literals, encoded, triple

FILES = {
    "release_table": "RELEASE.tsv",
    "producer_table": "PRODUCER.tsv",
    "endpoints": "ENDPOINTS.tsv",
    "catalogue": "CATALOGUE.json",
    "build_receipts": "CATALOGUE-BUILD-RECEIPTS.json",
    "resolver": "GO-RESOLVER.tsv",
    "go_excerpt": "GO.txt",
    "micro_excerpt": "MICRO.txt",
    "generator": "GENERATOR.txt",
    "locators": "SOURCE-LOCATORS.md",
}
CITATION_FIELD = re.compile(
    r"(?:^|[^a-z])(?:refs?|references?|citations?|publications?|"
    r"articles?|bibliograph(?:y|ies)|dois?|pmids?|pubmed)(?:$|[^a-z])", re.I
)
PUBMED_LITERAL = re.compile(
    r"""(?:\b(?:PMID|PubMed(?:[-_ ]?ID)?)\b["'\s:=]+|ncbi\.nlm\.nih\.gov/pubmed/)([1-9]\d*)""",
    re.I,
)


def supplied_files(pins, read):
    files = {key: read(key) for key in FILES}
    require(pins == {name: digest(files[key]) for key, name in FILES.items()},
            "The ten public source filenames or digests differ")
    for data in files.values():
        text = data.decode()
        require(not any(doi_literals(text)) and not PMID.search(text) and not PUBMED_LITERAL.search(text),
                "Supplied metadata contains a literal publication identifier")
    return files


def check_reading(case):
    extent = case["actual_reader_extent"]
    prep, assessor = extent["preparation"], extent["assessor"]
    require(
        encoded([prep[k] for k in ("whole_supplied_files", "source_groups", "article_pages",
                                   "abstract_characters", "images")]) == encoded([10, 2, 0, 0, 0])
        and prep["original_truncation_observed"] is False and prep["source_enrichment"] is False
        and encoded([assessor["whole_files_compared"], assessor["source_groups"]]) == encoded([10, 10])
        and assessor["numbered_source_text_matches_frozen_files"] is True
        and assessor["supplied_fragments_do_not_establish_full_upstream_reading"] is True
        and assessor["original_truncation_observed"] is False and assessor["recovery_required"] is False
        and len(assessor["group_token_counts"]) == 10
        and all(type(n) is int and n > 0 for n in assessor["group_token_counts"])
        and case["saved_schema_and_preservation"]["all10_positive_inputs_and3_controls_unchanged"] is True
        and "No article, abstract, publisher image, strain record or independent experiment was inspected."
        in extent["assessor_limits"]
        and extent["M1"] == "Supplied source/row and catalogue metadata provenance retains its attribution; "
        "no M5 article or abstract access inferred.",
        "Public source reading or attribution differs",
    )
    return extent


def catalogue_owner(files, release):
    catalogue = json.loads(files["catalogue"])
    pointer = catalogue["well_pointer"]
    kit, well = catalogue["kit_name"], catalogue["name"]
    # September comparison source 1408e709, mapping_file_utils.py:1195.
    require(all(type(name) is str and name.strip() for name in (kit, well))
            and release["subject"] == f"kgmicrobe.assay:{kit}_{well}".replace(" ", "_"),
            "Native kit and well differ from the released assay subject")
    (resolver,) = read_tsv(files["resolver"])
    locators = files["locators"].decode()
    require(
        catalogue["kit_pointer"] == "/api_kits/2" and pointer == "/api_kits/2/wells/8"
        and pointer in locators and re.search(r"\bassay_kits_simple\.json\b", locators)
        and "go_terms" in catalogue["item_keys"] and "wells" in catalogue["kit_keys"]
        and catalogue["go_terms"] == [resolver["original_id"]]
        and resolver["canonical_id"] == resolver["original_id"] == release["object"]
        and resolver["record_kind"] == "resolution" and resolver["disposition"] == "current"
        and json.loads(resolver["replacement_chain"]) == [release["object"]]
        and not any(CITATION_FIELD.search(k) for k in (
            *catalogue.keys(), *catalogue["item_keys"], *catalogue["kit_keys"]
        )),
        "Supplied catalogue owner, native reference schema or resolver differs",
    )
    snapshots = json.loads(files["build_receipts"])
    before, after = snapshots
    source = before["source"]
    require(
        [before["capture"], after["capture"]] == ["raw-before", "raw-after"]
        and encoded(source) == encoded(after["source"])
        and Path(source["resolved"]).name == "assay_kits_simple.json"
        and type(source["bytes"]) is int and source["bytes"] > 0
        and re.fullmatch(r"[a-f0-9]{64}", source["sha256"]) is not None,
        "Supplied catalogue input snapshots differ",
    )
    return pointer, {"captures": [before["capture"], after["capture"]],
                     "catalogue_sha256": source["sha256"], "catalogue_bytes": source["bytes"]}


def evidence(final, report, ident, read):
    case = final["case"]
    runtime = json.loads(read("public_runtime"))
    require(
        all(encoded(runtime[k]) == encoded(v) for k, v in case.items())
        and encoded(runtime["root_acceptance_receipt"]) == encoded(final["root_acceptance_receipt"])
        and triple(runtime["physical_identity"]) == ident,
        "Physical enrollment and public source extent disagree",
    )
    files = supplied_files(case["input_sha256"], read)
    _, release_raw = files["release_table"].splitlines(keepends=True)
    require(release_raw == read("release_line") and digest(release_raw) == ident[2],
            "Supplied table and enrolled release line differ")
    (release,) = read_tsv(files["release_table"])
    (producer,) = read_tsv(files["producer_table"])
    nodes = read_tsv(files["endpoints"])
    shape = case["source_contract"]
    sizes = [len(release), len(producer), [len(node) for node in nodes]]
    require(
        encoded([shape["release_fields"], shape["producer_fields"], shape["endpoint_fields"]])
        == encoded(sizes) == encoded([30, 13, [13, 13]])
        and all(release[k] == v for k, v in producer.items())
        and release["subject"].startswith("kgmicrobe.assay:") and release["object"].startswith("GO:")
        and {node["id"] for node in nodes} == {release["subject"], release["object"]}
        and release["primary_knowledge_source"] == "infores:assay-metadata"
        and release["publications"] == producer["publications"] == ""
        and report["record_resolution"] == "no_explicit_locator"
        and report["release_locators"] == report["unresolved_release_inputs"] == report["strains"] == [],
        "Release, producer, endpoints or ordinary citation lookup differs",
    )
    pointer, snapshots = catalogue_owner(files, release)
    roles = {
        "primary_source": release["primary_knowledge_source"],
        "release_publications": "", "producer_publications": "",
        "ordinary_bacdive_lookup": report["record_resolution"], "native_item_pointer": pointer,
        "immediate_item_citation_in_supplied_fields": False,
        "supplied_metadata_dois": [], "supplied_metadata_pmids": [], "direct_article_dois": [],
        "catalogue_build_input_snapshots": snapshots,
    }
    return roles, {k: case[k] for k in ("source_independent", "runtime_independent")}, check_reading(case)
