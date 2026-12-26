"""One nonblind, six-axis preparation for release 3451217. M1, 2026-12-09.

Reopen the original edge and nodes, the independent one-ordinal field index,
the same strain's identity readback/PDF and finite historical coverage inputs.
Only cell shape and source/identity evidence are returned in a private receipt.
"""
import argparse
import ast
import hashlib
import json
import subprocess
import zlib
from pathlib import Path

import yaml
from check_bacdive_140893_shape_model_20261209 import ancestry
from check_bacdive_shape_keywords_20261209 import edge_rows, require
from kg_microbe_curation.identity import occurrence_id
from link_bacdive_cell_shape_citations_20261209 import (
    FINALIZER,
    RAW_SHA,
    RELEASE,
    SCOPE,
    checked,
    digest,
    encoded,
    is_eligible,
    iter_records,
    masks,
    save_once,
)
from verify_bacdive_taxonomic_owner_paper_20261209 import DOI, PDF

from edgemech.occurrence_review import CATEGORIES

N, PNUM, SUBJ, OBJ = 3451217, 760955, 210235, 1296
FIELD = "f7c9062536c0e12749b4665deb77af30ba575bd0b8994223d4d39952141489eb"
FIELD_SUMMARY = "7b9abc805f0c5c2a69d1e06a17ed2a2aa95f18ba8d88847764739577617423fd"
IDENTITY = "7da73178632460f49ab701156cba1352528d5c8e3580c5acc787afc7a1e5cbbc"
CHECKER = "d128d8446c46dc7177cc038e130ca1807ef9618a62c04d45425da224ce287961"
RULE_FILE = ".claude/skills/kg-model-review/kg_model_review.py"
BASE = "1408e7099d039026d7611c240938d8e177753406"
M5_HISTORY = "685e0ad99653dda7af210defc9d13e9646dc8ecc3e748bddfa295dbd4bf2ac71"
ASSESSMENTS = "cc529d37fbfcd564821be13f7bbaa2fa57e55974a219667bca6b2a504d1598c8"


def raw_refs(path):
    [raw] = [entry for i, entry in iter_records(path) if i == 56102]
    require(raw["General"]["BacDive-ID"] == 133200, "Different retained strain")
    shape = raw["Morphology"]["cell morphology"]
    refs = raw["Reference"]
    results = []
    for n, ref_index, expected_id, url, role in (
            (0, 1, 24998, DOI, "article_doi"),
            (1, 3, 67771, "https://kctc.kribb.re.kr/En/Kctc", "collection_website")):
        ref = refs[ref_index]
        require((shape[n]["cell shape"], shape[n]["@ref"], ref["@id"], ref["doi/url"]) ==
                ("rod-shaped", expected_id, expected_id, url), "Shape reference did not resolve to that source")
        results.append({"raw_reference_id": expected_id, "pointer": f"/56102/Reference/{ref_index}/doi~1url",
                        "raw_locator": url, "source_role": role})
    return results


def paper_locations(pdf, parsed_identity):
    require(digest(pdf.read_bytes()) == PDF and parsed_identity["raw_designation"]["value"] == "LIP-5" and
            parsed_identity["doi"] == DOI, "Paper or strain identity differs")
    sections = []
    for page, style, page_hash, locators in (
        (2, "-raw", "469ec2c1c5efec05d053d7156126ab7b96c43936eea9262bfa5cc8d10b242cff",
         [("results", 3744, 3771)]),
        (3, "-layout", "342e4112ebe2662b27ba72265efd12ce51f4e862e72cd7bc7aad18d6b4ac7e3f",
         [("table_header", 22, 30), ("strain_number", 141, 160), ("table_first_morphology_value", 1058, 1096)])):
        text = subprocess.check_output(["pdftotext", "-f", str(page), "-l", str(page), style, str(pdf), "-"]).decode()
        require(digest(text.encode()) == page_hash, "Pinned page projection differs")
        for label, start, end in locators:
            sections.append({"section": label, "pdf_page": page, "printed_page": 4685 + page,
                             "page_projection": style, "page_projection_sha256": page_hash,
                             "start_char": start, "end_char": end,
                             "short_locator": " ".join(text[start:end].split())})
    return sections


def model_receipt(kg, manifest, edge, subject, obj):
    schema = hashlib.sha256()
    for filename in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = "data/raw/" + filename
        data = (kg / rel).read_bytes()
        schema.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
        if filename == "biolink-model.yaml":
            model = yaml.safe_load(data)
    require(schema.hexdigest() == manifest["provenance"]["repository_schema"]["digest"] and
            model["version"] == "4.4.2", "Changed release model")
    slot = model["slots"]["has phenotype"]
    require(edge["relation"] in slot["exact_mappings"] and
            (slot["domain"], slot["range"]) == ("biological entity", "phenotypic feature") and
            slot["domain"] not in ancestry(model["classes"], "organism taxon") and
            all(slot["range"] not in ancestry(model["classes"], c) for c in ("ontology class", "phenotypic quality")),
            "Changed formal domain/range or RO mapping")
    metpo_sha = "fbef7ad9b436b28c59d142876eac3d98ffcf1777edab33a67e35fabd841d391a"
    [metpo] = json.loads(checked(kg / "data/raw/metpo.json", metpo_sha))["graphs"]
    term = "https://w3id.org/metpo/1000681"
    [record] = [v for v in metpo["nodes"] if v["id"] == term]
    require(record["lbl"] == obj["name"] == "rod shaped" and record["meta"]["definition"]["val"] ==
            obj["description"] and "rod-shaped" in obj["synonym"].split("|") and
            {"sub": term, "pred": "is_a", "obj": "https://w3id.org/metpo/1000666"} in metpo["edges"],
            "Released object differs from defined cell shape")
    code = subprocess.check_output(["git", "-C", str(kg), "show", f"{BASE}:{RULE_FILE}"])
    require(digest(code) == CHECKER, "Changed release-base checker")
    tree = ast.parse(code)
    [fn] = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "_class_level_house_reason"]
    namespace = {}
    exec(compile(ast.Module([fn], type_ignores=[]), RULE_FILE, "exec"), namespace)
    hits = [namespace[fn.name](edge, side, subject["category"].split("|"), obj["category"].split("|"))
            for side in ("subject", "object")]
    require(hits == ["#643/#1000: taxon phenotype assertion to a phenotype ontology class"] * 2,
            "The exact project allowance did not apply at both endpoints")
    return {"release_schema_sha256": schema.hexdigest(), "model_version": model["version"], "metpo_sha256": metpo_sha,
            "original_relation_exact_mapping": edge["relation"], "strict_domain": "fails", "strict_range": "fails",
            "release_base": BASE, "release_base_checker_sha256": CHECKER, "allowance_function": fn.name,
            "release_project_exception": hits[0], "matched_sides": ["subject", "object"]}


def history(private, oid):
    root = private / "ordinal-index-full"
    idx = json.loads(checked(root / "manifest.json", "69b39e206edebedf1d06696b87285b879c775e1fd0796c61156c799057a4ecd3"))
    [part] = [p for p in idx["partitions"] if p["first"] <= N <= p["last"]]
    data = zlib.decompress(checked(root / part["file"], part["sha256"]))
    require(digest(data) == part["uncompressed_sha256"] and idx["release_manifest_sha256"] == RELEASE,
            "Different ordinal evidence index")
    value = data[N - part["first"]]
    ledger = json.loads(checked(private / "historical-candidates.json", idx["candidate_ledger_sha256"]))
    quotes = json.loads(checked(private / "historical-quote-release-full.json",
                                "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55"))
    c, q = oid in ledger["candidate_union_ids"], any(x["occurrence_id"] == oid for x in quotes["exact_release_links"])
    enc = idx["encoding"]
    require(c == bool(value & enc["historical_candidate_bit"]) and q == bool(value & enc["historical_ten_quote_bit"]),
            "Direct identities and frozen packed history disagree")
    return {"candidate_ledger_sha256": idx["candidate_ledger_sha256"], "membership_in_1287_candidate_ledger": c,
            "ten_quote_links_sha256": "92c0a199facced0f9a82294a3707c1eb90b60061e4b1c158d87a138795108e55",
            "membership_in_ten_quote_links": q, "ordinal_partition": part["index"], "packed_flag": value,
            "partition_sha256": part["sha256"], "baseline_frozen_in_this_index": idx["baseline_frozen"],
            "formal_queue_assigned_by_this_check": False}


def prepare(args):
    require(args.output.resolve().is_relative_to(args.private.resolve()) and
            args.private.stat().st_mode & 0o077 == 0, "Output must be inside the private evidence directory")
    evidence = json.loads(checked(args.field / "occurrences.jsonl", FIELD))
    summ = json.loads(checked(args.field / "summary.json", FIELD_SUMMARY))
    require((summ["ordinal"], summ["eligible"], summ["raw_sha256"], summ["generating_raw_version_certified"]) ==
            (N, 1, RAW_SHA, False) and evidence["raw_record_indices"] == [56102] and
            evidence["bacdive_id"] == 133200 and summ["occurrence_jsonl_sha256"] == FIELD, "Different field evidence")
    first, second = evidence["matching_field_observations"]
    for number, (obs, ref, item) in enumerate(((first, 24998, 1), (second, 67771, 3))):
        owner = f"/56102/Morphology/cell morphology/{number}"
        [link] = obs["reference_links"]
        [entry] = link["entries"]
        require((obs["owner_pointer"], obs["field_pointer"], obs["raw_shape"], link["ref_pointer"],
                 link["raw_reference_id"], link["resolution"], entry["raw_reference_id"], entry["reference_pointer"]) ==
                (owner, owner + "/cell shape", "rod-shaped", owner + "/@ref", ref, "unique", ref,
                 f"/56102/Reference/{item}"), "Misattributed morphology observation")
        require([d["normalized_doi"] for d in entry["doi_occurrences"] if d["role"] == "reference_doi"] ==
                ([DOI] if number == 0 else []), "Reference DOI roster differs")
    identity = json.loads(checked(args.identity, IDENTITY))
    paper = paper_locations(args.pdf, identity)
    source = args.kg / "data/transformed/bacdive"
    final = json.loads(checked(source / "source_finalization.json", FINALIZER))
    release = args.kg / "data/merged/20260929"
    manifest = json.loads(checked(release / "manifest.json", RELEASE))
    member = "merged-kg_edges.tsv"
    member_sha = manifest["members"][member]["sha256"]
    require(is_eligible(masks(args.private / "selected-review-scope-v1", member_sha), N), "Excluded occurrence")
    _, edges = edge_rows(release / member, member_sha, {N})
    keys, producer = edge_rows(source / "edges.tsv", final["members"]["edges.tsv"]["sha256"], {PNUM})
    nodes_sha = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    _, nodes = edge_rows(release / "merged-kg_nodes.tsv", nodes_sha, {SUBJ, OBJ})
    sha, original = edges[N]
    psha, projection = producer[PNUM]
    require(sha == evidence["row_sha256"] and projection == {k: original[k] for k in keys} and
            evidence["producer_rows"] == [{"row_number": PNUM, "sha256": psha}], "Original release/producer differs")
    def fields(source):
        return {key.decode(): value.decode() for key, value in source.items()}
    edge, subject, obj = map(fields, (original, nodes[SUBJ][1], nodes[OBJ][1]))
    require((edge["subject"], edge["predicate"], edge["object"], edge["relation"], edge["primary_knowledge_source"],
             edge["publications"]) == (subject["id"], "biolink:has_phenotype", obj["id"], "RO:0002200",
                                       "infores:bacdive", "https://bacdive.dsmz.de/strain/133200") and
            (subject["id"], subject["category"], subject["name"]) == ("kgmicrobe.strain:bacdive_133200",
            "biolink:OrganismTaxon", "bacdive_133200 as LIP-5 of NCBITaxon:1856322") and
            (obj["id"], obj["category"]) == ("METPO:1000681", "biolink:OntologyClass|biolink:PhenotypicQuality"),
            "Unexpected endpoints, provenance or predicate")
    oid = occurrence_id(manifest_sha256=RELEASE, member=member, member_sha256=member_sha, row_number=N, row_sha256=sha)
    require(oid == evidence["occurrence_id"], "Occurrence identity differs")
    assessments = json.loads(checked(args.assessments, ASSESSMENTS))
    require(assessments.keys() == CATEGORIES.keys() and all(v[0] in CATEGORIES[k] for k, v in assessments.items()),
            "Invalid six-axis vocabulary")
    m5 = json.loads(checked(args.finite_history, M5_HISTORY))
    require(m5["occurrence_id"] == oid and m5["formal_reviewer_input_read"] is False and
            len(m5["nonblind_inputs"]) == 10 and all(not r["match_counts"] for r in m5["nonblind_inputs"]),
            "Different M5 finite membership receipt")
    bounds = history(args.private, oid)
    bounds.update({"nonblind_m5_receipt_sha256": M5_HISTORY, "nonblind_m5_inputs": 10,
                   "exact_or_qualified_source_matches_in_tested_fields": 0,
                   "formal_reviewer_packet_opened": False})
    result = {"case": "nonblind provisional single-occurrence preparation", "native_review_saved": False,
              "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0, "occurrence_id": oid,
              "release_manifest_sha256": RELEASE, "scope_sha256": SCOPE, "release_member_sha256": member_sha,
              "release_row": N, "release_row_sha256": sha, "edge_fields": {k: edge[k] for k in
                  ("subject","predicate","object","relation","primary_knowledge_source","publications")},
              "producer_row": PNUM, "producer_row_sha256": psha, "producer_finalizer_sha256": FINALIZER,
              "node_member_sha256": nodes_sha, "subject": {"ordinal": SUBJ, "sha256": nodes[SUBJ][0],
                  "name": subject["name"], "category": subject["category"]}, "object": {"ordinal": OBJ,
                  "sha256": nodes[OBJ][0], "name": obj["name"], "category": obj["category"]},
              "field_evidence_sha256": FIELD, "raw_sha256": RAW_SHA, "field_observations": [first, second],
              "original_reference_locators": raw_refs(args.kg / "data/raw/bacdive_strains.json"),
              "doi": DOI, "pmid": "27958192", "publisher_pdf_sha256": PDF, "rights": "unknown",
              "type_identity_receipt_sha256": IDENTITY, "source_locators": paper, "prior_membership": bounds,
              "model": model_receipt(args.kg, manifest, edge, subject, obj), "assessments": assessments}
    data = encoded(result)
    save_once(args.output, data)
    checked(args.output, digest(data))
    print(digest(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("kg", "private", "field", "identity", "pdf", "assessments", "finite-history", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    prepare(parser.parse_args())
