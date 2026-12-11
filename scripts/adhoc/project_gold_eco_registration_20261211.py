"""Project an explicit GOLD-to-ENVO dictionary assertion for a frozen release row.

Inputs are a checksum-bound private plan, one existing physical occurrence check,
and local September source files. Outputs are case-local catalogue evidence.
2026-12-11.
"""

import argparse
import json
import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, checked, digest
from prepare_bactotraits_gc_1698245_20261211 import (
    as_fields,
    checked_identity,
    json_bytes,
    require,
    select_lines,
)

NS = {"rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#", "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
      "owl": "http://www.w3.org/2002/07/owl#", "skos": "http://www.w3.org/2004/02/skos/core#"}
GOLD = "https://w3id.org/gold.vocab/"
ENVO = "http://purl.obolibrary.org/obo/ENVO_"


def explicit_assertion(data, subject_label, target_id):
    """Require the complete label and exact-match assertion on the same GOLD class."""
    require(re.fullmatch(r"ENVO:[0-9]{8}", target_id), "Expected ENVO identifier")
    requested = ENVO + target_id.removeprefix("ENVO:")
    matches = []
    for element in ET.fromstring(data):
        subjects = [label.text for label in element.findall("rdfs:label", NS)]
        if not any(text and text.strip().lower() == subject_label.strip().lower() for text in subjects):
            continue
        links = [link.get(f"{{{NS['rdf']}}}resource") for link in element.findall("skos:exactMatch", NS)]
        iri = element.get(f"{{{NS['rdf']}}}about", "")
        if element.tag != f"{{{NS['owl']}}}Class" or not iri.startswith(GOLD):
            require(not links, "Different labelled subject carrying an exact match")
            continue
        require(len(iri) > len(GOLD) and len(subjects) == 1, "Incomplete or ambiguously labelled class")
        matches.append((iri, subjects[0], links))
    require(len(matches) == 1, "Expected one GOLD vocabulary class for the native label")
    iri, label, links = matches[0]
    require(links == [requested], "Expected the unique class to carry the released exact-match target")
    return {"subject_iri": iri, "label": label, "predicate_iri": NS["skos"] + "exactMatch", "object_iri": requested}


def run(config, pin, out):
    cfg = json.loads(checked(config, pin))
    root = Path(cfg["data"])
    manifest = json.loads(checked(root / "merged/20260929/manifest.json", RELEASE))
    final = json.loads(checked(root / "transformed/gold/source_finalization.json", cfg["finalization_sha256"]))
    require(final["source"] == "gold", "Different producer")
    case, = json.loads(checked(Path(cfg["physical"]), cfg["physical_sha256"]))["rows"]
    n = case["ordinal"]
    require(type(n) is int and n > 0 and case["eligible"] is True and all(case[k] is False for k in
            ("already_observed", "historical_overlap", "frozen_overlap")), "Different physical eligibility")

    def rows(path, sha, positions):
        require(all(type(p) is int and p > 1 for p in positions), "Expected physical TSV line numbers")
        h, chosen = select_lines(root / path, sha, {p - 1 for p in positions})
        data = [chosen[p - 1] for p in positions]
        return h + b"".join(data), [as_fields(h, v) for v in data], data

    release, (edge,), (line,) = rows("merged/20260929/merged-kg_edges.tsv", MEMBER, [n + 1])
    require(checked_identity(n, line) == (case["occurrence_id"], case["row_sha256"]), "Different physical original")
    producer, (source,), _ = rows("transformed/gold/edges.tsv", final["members"]["edges.tsv"]["sha256"], [cfg["producer_line"]])
    require(all(edge[k] == v for k, v in source.items()) and re.fullmatch(r"gold\.ecosystem:[0-9]+", edge["subject"])
            and edge["predicate"] == "biolink:exact_match" and edge["relation"] == "skos:exactMatch"
            and edge["primary_knowledge_source"] == "infores:gold" and edge["knowledge_level"] == "knowledge_assertion"
            and edge["agent_type"] == "manual_agent" and edge["publications"] == "", "Different dictionary mapping")
    native, (gold,), _ = rows("raw/gold/GOLD_nodes.tsv", cfg["gold_nodes_sha256"], [cfg["native_line"]])
    endpoints, (left, right), _ = rows("merged/20260929/merged-kg_nodes.tsv",
                                       manifest["members"]["merged-kg_nodes.tsv"]["sha256"], cfg["endpoint_lines"])
    envo_input = root / "transformed/ontologies/envo_nodes.tsv"
    envo_pin, = [v["sha256"] for v in final["inputs"] if Path(v["path"]) == envo_input]
    target, (envo,), _ = rows(envo_input, envo_pin, [cfg["envo_input_line"]])
    require(gold["provided_by"] == "infores:gold" and gold["id"] == left["id"] == edge["subject"]
            and gold["name"] == left["name"] and gold["name"].strip() and envo["id"] == right["id"] == edge["object"]
            and envo["name"] == right["name"] and envo["name"].strip(), "Different dictionary endpoints")
    source_file = checked(root / "raw/gold_ontology.owl", cfg["gold_ontology_sha256"])
    assertion = explicit_assertion(source_file, gold["name"], envo["id"])
    assertion.update(ontology_sha256=digest(source_file), release_revision=manifest["provenance"]["commit"],
                     release_row_sha256=case["row_sha256"], native_line=cfg["native_line"], producer_line=cfg["producer_line"])
    for filename, content in (("RELEASE.tsv", release), ("PRODUCER.tsv", producer), ("GOLD-NODE.tsv", native),
                              ("RELEASE-NODES.tsv", endpoints), ("ENVO-NODE.tsv", target),
                              ("GOLD-ASSERTION.json", json_bytes(assertion))):
        publish(out / filename, content, allow_identical=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("config", type=Path)
    cli.add_argument("sha256")
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    run(args.config, args.sha256, args.out)
