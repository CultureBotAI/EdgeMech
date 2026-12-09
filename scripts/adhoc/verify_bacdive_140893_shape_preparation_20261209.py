"""Replay one provisional cell-shape preparation, 2026-12-09, with the #323 label finding.

Inputs: the KG-Microbe checkout and private field pilot, nomenclature and paper receipts.
Output: bounded JSON on stdout with no paper text or scientific credit. No source writes.
"""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

PACKET = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-140893-cell-shape-20261209.yaml"
PACKET_SHA = "6c2cc955c004aeee1f3a3b7350a37faf94e867b5e71d81d30f3c93382d9a3e61"
PILOT = "023630a549784fce2616f2b68280cc9946a92dd32d08861338dce6fc15aa48c9"
INDEPENDENT = "0b13751090eed32b8db116b859e061ae8000d59b01d1d2555b842a158ccc4214"
# A revised interpretation needs a new authored assessment. Updating only the
# outer packet pin cannot turn technical replay into an independent judgment.
INTERPRETATION_SHA = "0257a0ec26ee54b0228ee147b0e7101d3113f0b827b52c301ffe7420d2fe512f"
PAPER_SOURCES = {
    "kacc16954-paper-replay.json": ("339370bc4a0445510c8fc69c323f9f9c10a16c4abbf14d9e8f7026b2564be4de", "quotation"),
    "kim2016-formal-description-excerpt.json": ("db057bc4633e05c146f42774e27c1801ce3fd70bc9434631e5da26b884a28be7", "body_excerpt"),
    "kim2016-formal-description-cell-shape.json": ("38e484118e4984f7c433768a5a2043ffcc8a8379d09867e0b8f79b966832afa2", "morphology_passage"),
}


def require(result, message):
    if not result:
        raise ValueError(message)


def checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"Changed input: {path.name}")
    return data


def check_interpretation(packet):
    from edgemech.occurrence_review import CATEGORIES

    require(packet["status"] == "provisional_evidence_preparation" and packet["native_review_saved"] is False
            and all(type(packet[k]) is int and packet[k] == 0
                    for k in ("scientific_review_credit", "calibration_credit", "production_credit")),
            "Preparation cannot confer scientific or persistence credit")
    axes = {axis: value["category"] for axis, value in packet["assessments"].items()}
    require(axes.keys() == CATEGORIES.keys() and all(value in CATEGORIES[axis] for axis, value in axes.items()),
            "Invalid categorical preparation")
    material = {k: packet[k] for k in ("identity_scope", "biological_observation", "assessments")}
    digest = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    require(digest == INTERPRETATION_SHA, f"Authored interpretation requires separate review: {digest}")
    return axes


def tsv_rows(directory, manifest, name, selected):
    """Verify member bytes and the requested data rows from the same open stream."""
    result = []
    with (directory / name).open("rb") as stream:
        header = stream.readline()
        h = hashlib.sha256(header)
        keys = header.decode().rstrip("\r\n").split("\t")
        for number, line in enumerate(stream, 1):
            h.update(line)
            if number in selected:
                require(hashlib.sha256(line).hexdigest() == selected[number], "Changed selected TSV row")
                result.append(dict(zip(keys, line.decode().rstrip("\r\n").split("\t"), strict=True)))
    require(h.hexdigest() == manifest["members"][name]["sha256"] and len(result) == len(selected),
            f"Member or ordinal mismatch: {name}")
    return result


def check_source(evidence, packet):
    release, source = packet["release"], packet["bacdive"]
    row = json.loads(checked(evidence / "bacdive-shape-field-pilot-v2/occurrences.jsonl", PILOT))
    summary = json.loads(checked(evidence / "bacdive-shape-field-pilot-v2/summary.json",
                                 "fca156b0f23bffa3757fa42868d04d15aec1e1a4a29a6b2be108e39fd2921479"))
    require((summary["raw_sha256"], summary["producer_finalization_sha256"], summary["scope_sha256"],
             summary["generating_raw_version_certified"], summary["occurrence_jsonl_sha256"]) ==
            (source["raw_json_sha256"], source["producer_finalization_sha256"], release["scope_manifest_sha256"],
             source["generating_raw_certified"], PILOT), "Raw, generating version or population differs")
    proof = json.loads(checked(evidence / "independent-bacdive-shape-4421356-v2.json", INDEPENDENT))
    scope = packet["identity_scope"]
    require((scope["subject_record"], scope["shape_term"], scope["reported_shape"], row["relation"]) ==
            (release["fields"]["subject"], row["object"], source["value"], release["fields"]["relation"]),
            "Biological assertion differs from the released row or raw observation")
    require((row["occurrence_id"], row["row_sha256"], row["row_number"], row["object"]) ==
            (release["occurrence_id"], release["row_sha256"], release["ordinal"], release["fields"]["object"]),
            "Field observation belongs to a different occurrence")
    [obs] = row["matching_field_observations"]
    [link] = obs["reference_links"]
    [entry] = link["entries"]
    [citation] = entry["doi_occurrences"]
    [producer] = row["producer_rows"]
    require((proof["eligible"], proof["ordinal"], proof["raw_bacdive_id"], proof["release_row_sha256"]) ==
            (True, release["ordinal"], source["record_id"], release["row_sha256"]), "Eligibility/strain differs")
    require((producer["row_number"], producer["sha256"]) == (source["producer_row"], source["producer_row_sha256"]),
            "Producer occurrence differs")
    require((obs["field_pointer"], obs["raw_shape"], link["ref_pointer"], link["raw_reference_id"],
             entry["raw_reference_id"], entry["reference_pointer"], link["resolution"]) ==
            (source["field_pointer"], source["value"], source["reference_pointer"], source["reference_id"],
             source["reference_id"], source["reference_entry"], "unique"), "BacDive field reference differs")
    require((citation["pointer"], citation["role"], citation["normalized_doi"]) ==
            (source["doi_pointer"], source["reference_role"], packet["paper"]["doi"]) ==
            (proof["doi_pointer"], proof["doi_role"], proof["normalized_doi"]), "Bibliographic route differs")
    names = json.loads(checked(evidence / "kacc16954-nomenclature/raw-v2.json",
                               "07fcad56bbd564ccd99b1c7dffed7bb3d45fdc42757e2d8dd8dd15b0cda27fe0"))
    record = names["record"]
    require(names["sha256"] == source["raw_json_sha256"] and record["index"] == row["raw_record_indices"][0]
            and record["accessions"]["/63805/External links/culture collection no."] == "KACC 16954, JCM 30862"
            and record["designation"] == "5GH218-14" and "5GH18-14" in record["history"]["history"],
            "Strain name or retained accession bridge differs")


def check_model(kg, manifest, packet, obj, subject):
    auth = packet["authorities"]
    h = hashlib.sha256()
    for name in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = f"data/raw/{name}"
        data = (kg / rel).read_bytes()
        h.update(rel.encode() + b"\0" + hashlib.sha256(data).digest() + b"\0")
        if name == "biolink-model.yaml":
            model = yaml.safe_load(data)
    require(h.hexdigest() == auth["release_schema_sha256"] == manifest["provenance"]["repository_schema"]["digest"]
            and model["version"] == auth["model_version"], "Release model differs")
    pred = model["slots"]["has phenotype"]
    require((pred["domain"], pred["range"]) == ("biological entity", "phenotypic feature")
            and packet["release"]["fields"]["relation"] in pred["exact_mappings"], "Predicate authority differs")
    require(subject["category"] == "biolink:OrganismTaxon" and "5GH218-14" in subject["name"]
            and obj["category"].split("|") == ["biolink:OntologyClass", "biolink:PhenotypicQuality"],
            "Released categories or label differ")
    classes = model["classes"]
    require(classes["organism taxon"]["is_a"] == "named thing" and classes["ontology class"]["mixin"]
            and classes["phenotypic quality"]["is_a"] == "organism attribute", "Category authority differs")
    [graph] = json.loads(checked(kg / "data/raw/metpo.json", auth["metpo_sha256"]))["graphs"]
    curie = "https://w3id.org/metpo/1000681"
    [term] = [t for t in graph["nodes"] if t["id"] == curie]
    require(graph["meta"]["version"] == auth["metpo_version"]
            and (term["lbl"], term["meta"]["definition"]["val"]) == (obj["name"], obj["description"])
            and {"sub": curie, "pred": "is_a", "obj": "https://w3id.org/metpo/1000666"} in graph["edges"]
            and packet["bacdive"]["value"] in obj["synonym"].split("|"), "METPO term differs")


def check_paper(evidence, paper, scope):
    quotes = []
    for name, (digest, field) in PAPER_SOURCES.items():
        source = json.loads(checked(evidence / "paper-v2" / name, digest))
        require(source["doi"] == paper["doi"] and source["pmid"] == paper["pmid"], "Paper identity differs")
        quotes.append(source[field])
    require(hashlib.sha256(quotes[-1].encode()).hexdigest() == paper["shape_excerpt_sha256"]
            and scope["paper_extent"] == "formal_species_description" and source["section"] == paper["section"]
            and source["species"] == scope["organism"] and source["culture_collections"] == scope["deposits"]
            and source["type_strain_designation"] == scope["formal_type_designation"], "Morphology or strain attribution differs")
    counts = [len(q.split()) for q in quotes]
    total = sum(len(q.split()) for q in set(quotes))
    require(paper["known_private_distinct_excerpt_words"] == dict(zip(
        ("abstract_identity", "formal_identity", "formal_morphology", "total"), [*counts, total], strict=True)),
        "Source-wide excerpt count differs")
    xml = ET.fromstring(checked(evidence / "pubmed-26763907.xml",
                                "e221d66b665945f91fd0cee27c533d0e5cf414b2fb4a54f017af683084852b79"))
    abstract = " ".join("".join(element.itertext()) for element in xml.findall(".//Article/Abstract/AbstractText"))
    require(scope["discrepant_abstract_designation"] in abstract.partition(".")[0]
            and scope["discrepant_abstract_designation"] != scope["formal_type_designation"],
            "Conflicting abstract designation differs")
    names = [f"{a.findtext('ForeName')} {a.findtext('LastName')}" for a in xml.findall(".//AuthorList/Author")]
    require(names == paper["authors"] and xml.findtext(".//ArticleId[@IdType='doi']") == paper["doi"]
            and "".join(xml.find(".//ArticleTitle").itertext()) == paper["title"], "Bibliography differs")
    return total


def verify(kg, evidence):
    from kg_microbe_curation.identity import occurrence_id

    packet = yaml.safe_load(checked(PACKET, PACKET_SHA))
    axes = check_interpretation(packet)
    release, auth = packet["release"], packet["authorities"]
    directory = kg / "data/merged/20260929"
    manifest = json.loads(checked(directory / "manifest.json", release["manifest_sha256"]))
    member = release["member"]
    require(manifest["members"][member]["sha256"] == release["member_sha256"] and
            manifest["members"]["merged-kg_nodes.tsv"]["sha256"] == auth["node_member_sha256"], "Release mismatch")
    [edge] = tsv_rows(directory, manifest, member, {release["ordinal"]: release["row_sha256"]})
    require(all(edge[k] == v for k, v in release["fields"].items()), "Original assertion differs")
    oid = occurrence_id(manifest_sha256=release["manifest_sha256"], member=member, member_sha256=release["member_sha256"],
                        row_number=release["ordinal"], row_sha256=release["row_sha256"])
    require(oid == release["occurrence_id"], "Occurrence identifier mismatch")
    obj, subject = tsv_rows(directory, manifest, "merged-kg_nodes.tsv", {
        auth["object_node_ordinal"]: auth["object_node_sha256"], auth["subject_node_ordinal"]: auth["subject_node_sha256"]})
    require((subject["id"], obj["id"]) == (edge["subject"], edge["object"]), "Endpoint mismatch")
    check_source(evidence, packet)
    check_model(kg, manifest, packet, obj, subject)
    total = check_paper(evidence, packet["paper"], packet["identity_scope"])
    return {"occurrence_id": oid, "packet_sha256": PACKET_SHA, "assessments": axes,
            "source_replay_verified": True, "authored_interpretation_sha256": INTERPRETATION_SHA,
            "known_private_distinct_excerpt_words": total, "native_review_saved": packet["native_review_saved"],
            "scientific_review_credit": packet["scientific_review_credit"], "calibration_credit": packet["calibration_credit"],
            "production_credit": packet["production_credit"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.kg, args.evidence), sort_keys=True))
