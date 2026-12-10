"""Join measured source access for the 53 remaining #816 DOI keys, 2026-12-10.

Read five pinned private reports and their selected controls from the audit root.
Write a private metadata table after verifying the single-DOI pilot. No network.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from bacdive_exception_article_inventory_20261210 import encoded
from bacdive_private_report_20261210 import publish
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

BASE = "bacdive-citation-source-index-20261210/all-final.json.gz"
MED = "six-med-abstract-field-20261210/full.json"
GRAPH = "six-med-abstract-field-20261210/academic-graph-two/verified-two.json"
INDEX = "bacdive-residual-47-doi-index-20261210/full.json"
PUBLISHER = "bacdive-publisher-abstract-46-20261210/full.json"
PINS = {
    BASE: "f255e8b2f05a49797a3facbd02cf64e489446c1cad2ef346f300b0f09e9794d8",
    MED: "acd74891a96105f1b88d3b717e3ce7b7b0fdf03c43dc2fc0b58cea4effbbdf0a",
    GRAPH: "c9311fec43a15aab802baa0cadacfac8f5f807d9c476aaf6d11614187680f117",
    INDEX: "34f3c760b36e412d32d4a8bf70abc00ddf65ea1831b2b9365061bc8201dec9e4",
    PUBLISHER: "3e6b1470c970e6791c99e85732a49dca8abf9cda3bdb4e95647c12afc868d6a8",
}
PILOT = "10.1099/00207713-30-1-53"
CONTROLS = {PILOT: "micro-control.json", "10.1007/bf00305357": "spring-control.json"}
GRAPH_FILES = {"10.1002/cbic.201300384": "cbic.json", "10.1093/gbe/evx024": "gbe.json"}


def load(root, name):
    raw = checked_file(root / name, PINS[name])
    return json.loads(gzip.decompress(raw) if name == BASE else raw)


def med_observations(root, doi, previous, med, graph):
    pair, = previous["pairs"]
    require(med["pmid"] == pair["pmid"] and med["core_response_sha256"] in pair["core_response_sha256"],
            "Historical MED identity differs")
    crossref = med["crossref"]
    observations = {
        "historical_med": {"pmid": pair["pmid"], "pmcid": med["pmcid"], "core_field": med["core"],
                           "response_sha256": med["core_response_sha256"]},
        "crossref": {"state": crossref["field_state"], "doi_and_normalized_title_match": True,
                     "raw_abstract_sha256": crossref["raw_sha256"], "plain_characters": crossref["plain_characters"],
                     **med["registry_proof"]},
    }
    require(crossref["normalized_title_match"], "Crossref title differs")
    if crossref["field_state"] == "TEXT":
        return observations, "crossref_deposited_abstract"
    entry = graph[doi]
    ids = entry["external_ids"]
    require((ids["DOI"].lower(), ids["PubMed"], "PMC" + ids["PubMedCentral"])
            == (doi, pair["pmid"], med["pmcid"]), "Academic Graph identifiers differ from MED")
    path = Path(GRAPH).parent / GRAPH_FILES[doi]
    source = json.loads(checked_file(root / path, entry["response_sha256"]))
    require(source["paperId"] == entry["paper_id"] and source["externalIds"] == ids
            and digest(source["abstract"].encode()) == entry["abstract_sha256"]
            and len(source["abstract"]) == entry["abstract_characters"], "Academic Graph response differs")
    observations["semantic_scholar"] = {
        "request": "https://api.semanticscholar.org/graph/v1/paper/DOI:" + doi + "?fields=title,externalIds,abstract",
        "file": str(path), "reported_ids": ids, "paper_id": entry["paper_id"],
        "abstract_characters": entry["abstract_characters"], "abstract_sha256": entry["abstract_sha256"],
        "response_sha256": entry["response_sha256"], "local_record_sha256": entry["local_canonical_sha256"],
    }
    return observations, "academic_graph_abstract_field"


def field_observations(root, doi, previous, index, publishers):
    source = index["source"]
    require((index["literal"], index["work"], index["historical_pmid"])
            == (doi, previous["work_doi"], None), "Reference DOI identity differs")
    observations = {"semantic_scholar": {"state": index["state"], **source},
                    "raw_item_historical_pmid": None}
    if index["state"] == "exact_work_abstract_returned":
        return observations, "academic_graph_abstract_field"
    publisher = publishers["rows"][doi]
    require(publisher["literal_doi"] == doi and publisher["secondary_index_receipt_sha256"] == source["receipt_sha256"],
            "Publisher and secondary-index receipts differ")
    observations["publisher"] = {field: publisher[field] for field in (
        "publisher", "publisher_status", "route_sources", "systematic_access_limit", "publisher_evidence"
    )}
    if publisher["publisher_status"] == "complete_publisher_abstract_observed":
        pin = publishers["individual_receipt_sha256"][doi]
        control = Path(PUBLISHER).parent / CONTROLS[doi]
        require(json.loads(checked_file(root / control, pin)) == publisher["publisher_evidence"],
                "Publisher abstract receipt differs")
        observations["publisher"].update(receipt_file=str(control), receipt_sha256=pin)
        return observations, "publisher_abstract"
    return observations, publisher["publisher_status"]


def report(root, verified_pilot):
    base = load(root, BASE)
    med_report, graph_report = load(root, MED), load(root, GRAPH)
    med = {row["doi"]: row for row in med_report["rows"]}
    graph = {row["doi"]: row for row in graph_report["rows"]}
    index = load(root, INDEX)["rows"]
    publishers = load(root, PUBLISHER)
    require(graph_report["six_record_predecessor_sha256"] == PINS[MED]
            and publishers["previous_report_sha256"] == PINS[INDEX], "Predecessor receipts differ")
    require(len(med) == len(med_report["rows"]) == 6 and len(index) == 47 and med.keys().isdisjoint(index),
            "Residual DOI populations differ")
    require(graph.keys() == {d for d, row in med.items() if row["crossref"]["field_state"] == "ABSENT"}
            and publishers["rows"].keys() == {d for d, row in index.items() if row["state"] != "exact_work_abstract_returned"},
            "Secondary or publisher follow-up population differs")
    non_dataset = {d for d, row in base["rows"].items() if row["group"] != "straininfo_dataset"}
    prior_text = {d for d in non_dataset if base["rows"][d]["text_evidence"]}
    residuals = med.keys() | index.keys()
    require(non_dataset - prior_text == residuals, "Residuals differ from source-index gap")

    def observation(doi):
        previous = base["rows"][doi]
        if doi in med:
            require(previous["group"] == "historical_med_match", "Wrong historical DOI group")
            evidence, status = med_observations(root, doi, previous, med[doi], graph)
        else:
            require(previous["group"] == "no_same_item_pmid", "Wrong field DOI group")
            evidence, status = field_observations(root, doi, previous, index[doi], publishers)
        return {"work_doi": previous["work_doi"], "group": previous["group"],
                "raw_mention_counts": previous["raw_mention_counts"],
                "baseline_text_sources": previous["text_evidence"], "status": status, "observations": evidence}

    rows = {PILOT: observation(PILOT)}
    result = {"sources_sha256": PINS, "rows": rows, "new_scientific_assessments": 0}
    if not verified_pilot:
        return result
    require(verified_pilot.read_bytes() == encoded(result), "Saved one-DOI pilot differs")
    for doi in sorted(residuals - {PILOT}):
        rows[doi] = observation(doi)
    added = {d for d, row in rows.items() if row["status"] in {
        "crossref_deposited_abstract", "academic_graph_abstract_field", "publisher_abstract"
    }}
    result["summary"] = {"residual_literal_keys": len(rows), "source_statuses": dict(Counter(r["status"] for r in rows.values())),
                         "new_keys_with_text_observed": len(added), "prior_keys_with_text_observed": len(prior_text),
                         "union_keys_with_text_observed": len(prior_text | added), "non_dataset_keys": len(non_dataset),
                         "remaining_without_text": len(non_dataset - (prior_text | added)), "all_literal_keys": len(base["rows"])}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--verified-pilot", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    publish(args.out, encoded(report(args.root, args.verified_pilot)), allow_identical=True)


if __name__ == "__main__":
    main()

