"""Attach the source roles of a GOLD mapping to a dated census, #321, 2026-12-12.

Use the pinned public case, local neutral packet, profile and citation readers.
Run pilot, reopen its evidence, then run full to build the local successor index.
"""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from append_metatraits_summary_citation_20261212 import projected_row
from enroll_bounded_public_metadata_20261212 import COMBINED_FORMAT, checked_case
from enroll_madin_public_projection_20261212 import (
    citation_indexes,
    citation_readers,
    manifest_members,
)
from enroll_one_public_ordinary_20261211 import require_fields
from nonblind_six_axis_coverage_20261209 import pinned, require


def gold_context(members, identity):
    release, release_hash = projected_row(members["neutral/RELEASE.tsv"])
    producer, producer_hash = projected_row(members["neutral/PRODUCER.tsv"])
    gold, _ = projected_row(members["neutral/GOLD-NODE.tsv"])
    envo, _ = projected_row(members["neutral/ENVO-NODE.tsv"])
    assertion = json.loads(members["neutral/GOLD-ASSERTION.json"])
    require(
        release_hash == identity["row_sha256"] == assertion["release_row_sha256"],
        "Different release identity",
    )
    require(all(release[key] == value for key, value in producer.items()), "Different producer row")
    require_fields(
        release,
        subject=gold["id"],
        object=envo["id"],
        predicate="biolink:exact_match",
        relation="skos:exactMatch",
        primary_knowledge_source="infores:gold",
        publications="",
        source_citation="",
        source_citation_base64="",
        prego_evidence="",
        prego_evidence_url="",
    )
    require_fields(producer, publications="")
    require_fields(gold, provided_by="infores:gold", name=assertion["label"])
    require(release["object"].startswith("ENVO:"), "Expected ENVO endpoint")
    ns = {
        "owl": "http://www.w3.org/2002/07/owl#",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
        "skos": "http://www.w3.org/2004/02/skos/core#",
    }
    namespaces = " ".join(f'xmlns:{key}="{uri}"' for key, uri in ns.items())
    fragment = members["neutral/GOLD-CLASS.xml.txt"].decode()
    tree = ET.fromstring(f"<root {namespaces}>{fragment}</root>")
    (selected,) = list(tree)
    label = selected.findtext("rdfs:label", namespaces=ns)
    (target,) = selected.findall("skos:exactMatch", ns)
    require(
        selected.tag == "{" + ns["owl"] + "}Class" and label == gold["name"],
        "Different vocabulary class",
    )
    require_fields(
        assertion,
        subject_iri=selected.attrib["{" + ns["rdf"] + "}about"],
        predicate_iri=ns["skos"] + "exactMatch",
        object_iri="http://purl.obolibrary.org/obo/" + release["object"].replace(":", "_"),
    )
    require(
        target.attrib["{" + ns["rdf"] + "}resource"] == assertion["object_iri"],
        "Different mapping target",
    )
    # Only these properties are present in the supplied complete class excerpt.
    expected = {
        "{" + ns["rdfs"] + "}subClassOf",
        "{" + ns["rdfs"] + "}label",
        "{" + ns["skos"] + "}exactMatch",
        "{" + ns["skos"] + "}inScheme",
    }
    require(
        len(selected) == len(expected)
        and set(selected.attrib) == {"{" + ns["rdf"] + "}about"}
        and not (selected.text or "").strip()
        and {child.tag for child in selected} == expected
        and all(len(child) == 0 and not (child.tail or "").strip() for child in selected)
        and all(
            not child.attrib
            if child.tag == "{" + ns["rdfs"] + "}label"
            else set(child.attrib) == {"{" + ns["rdf"] + "}resource"}
            and not (child.text or "").strip()
            for child in selected
        ),
        "Mapping excerpt has additional annotations",
    )
    return dict(
        vocabulary_assertion=assertion,
        dictionary_identifier=gold["id"],
        dictionary_label=label,
        target_identifier=envo["id"],
        target_label=envo["name"],
        vocabulary_iri_to_dictionary_id="shared_label",
        producer_row_sha256=producer_hash,
        release_row_sha256=release_hash,
        supplied_mapping_article_identifiers=[],
        paper_or_abstract_read=False,
        archived_per_row_execution_trace=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("pilot", "full"))
    for name in ("root", "public", "profile", "citation-readers"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--profile-sha256", required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    profile = json.loads(pinned(args.profile, args.profile_sha256))
    require_fields(profile, format=COMBINED_FORMAT)
    pilot, _ = checked_case(root, args.public, profile)
    directory = root / profile["source_directory"]
    members = manifest_members(
        directory, pinned(directory / "NEUTRAL.sha256", profile["neutral_sha256"])
    )
    context = gold_context(members, pilot["physical_identity"])
    with citation_readers(args.citation_readers) as readers:
        citation_indexes(
            root, args.phase == "full", profile, readers, pilot, source_context=context
        )


if __name__ == "__main__":
    main()
