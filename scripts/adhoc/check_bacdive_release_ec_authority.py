"""Check released BacDive EC objects against the archived enzyme ontology.

EdgeMech, 2026-12-14. Inputs are pinned KGX release TSV and EC RDF/XML.
The JSON output retains physical counts by predicate, the archived class status
and the named targets of explicit IAO replacement declarations.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS

EC = "https://bioregistry.io/eccode:"
REPLACED_BY = URIRef("http://purl.obolibrary.org/obo/IAO_0100001")


def class_metadata(graph, subject):
    flags = set()
    for value in graph.objects(subject, OWL.deprecated):
        lexical = str(value).strip()
        if not isinstance(value, Literal) or value.ill_typed or lexical not in {"true", "1", "false", "0"}:
            raise ValueError("Invalid or inconsistent owl:deprecated value")
        flags.add(lexical in {"true", "1"})
    if len(flags) > 1:
        raise ValueError("Invalid or inconsistent owl:deprecated value")

    targets = set(graph.objects(subject, REPLACED_BY))
    for restriction in graph.objects(subject, RDFS.subClassOf):
        if (
            (restriction, RDF.type, OWL.Restriction) in graph
            and (restriction, OWL.onProperty, REPLACED_BY) in graph
        ):
            targets.update(graph.objects(restriction, OWL.someValuesFrom))
    labels = {
        str(label) for label in graph.objects(subject, RDFS.label) if isinstance(label, Literal)
    }
    return {
        "status": "deprecated" if True in flags else "present_without_deprecation",
        "labels": sorted(labels - {""}),
        "replacement_iris": sorted(str(target) for target in targets if isinstance(target, URIRef)),
    }


def read_authority(path, expected_sha):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha:
        raise ValueError("EC authority digest mismatch")
    graph = Graph().parse(data=data, publicID=path.resolve().as_uri(), format="xml")
    versions = {
        version
        for ontology in graph.subjects(RDF.type, OWL.Ontology)
        for version in graph.objects(ontology, OWL.versionIRI)
    }
    classes = {
        "EC:" + str(subject).removeprefix(EC): class_metadata(graph, subject)
        for subject in graph.subjects(RDF.type, OWL.Class)
        if isinstance(subject, URIRef) and str(subject).startswith(EC)
    }
    if not classes or len(versions) != 1 or not isinstance(next(iter(versions)), URIRef):
        raise ValueError("Expected named EC classes and one version IRI")
    return classes, str(versions.pop())


def release_counts(path, expected_sha, ordinal):
    counts = defaultdict(Counter)
    with path.open("rb") as stream:
        first = stream.readline()
        sha = hashlib.sha256(first)
        header = first.rstrip(b"\r\n").split(b"\t")
        if len(set(header)) != len(header):
            raise ValueError("Duplicate release header fields")
        obj, src, pred = [header.index(k) for k in (b"object", b"primary_knowledge_source", b"predicate")]
        total = 0
        for total, raw in enumerate(stream, 1):
            sha.update(raw)
            if (ordinal is not None and total != ordinal) or b"EC:" not in raw:
                continue
            fields = raw.rstrip(b"\r\n").split(b"\t")
            if fields[src] == b"infores:bacdive" and fields[obj].startswith(b"EC:"):
                counts[fields[obj].decode()][fields[pred].decode()] += 1
    if sha.hexdigest() != expected_sha:
        raise ValueError("Release digest mismatch")
    if ordinal is not None and not counts:
        raise ValueError("Pilot ordinal does not select a released BacDive EC object")
    return total, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("authority", "release", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("authority-sha256", "release-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    classes, version = read_authority(args.authority, args.authority_sha256)
    population, counts = release_counts(args.release, args.release_sha256, args.ordinal)
    rows = []
    for key, preds in sorted(counts.items()):
        metadata = classes.get(key, {"status": "absent", "labels": [], "replacement_iris": []})
        rows.append({"object": key, "originals": sum(preds.values()), "predicates": dict(preds), **metadata})
    result = {
        "release_sha256": args.release_sha256,
        "authority_sha256": args.authority_sha256,
        "version_iri": version,
        "named_ec_classes": len(classes),
        "physical_population": population,
        "selected_ordinal": args.ordinal,
        "objects": rows,
    }
    with staged_output(args.output) as tmp:
        tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
