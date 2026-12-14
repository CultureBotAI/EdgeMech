"""Check released BacDive EC objects against the archived enzyme ontology.

EdgeMech, 2026-12-14. Inputs are pinned KGX release TSV and EC RDF/XML.
The JSON output retains physical counts by predicate, the archived class status
and the named targets of explicit IAO replacement declarations.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from compare_bacdive_aerobe_pairs_1111_20261213 import staged_output

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
OWL = "{http://www.w3.org/2002/07/owl#}"
RDFS = "{http://www.w3.org/2000/01/rdf-schema#}"
OBO = "{http://purl.obolibrary.org/obo/}"
EC = "https://bioregistry.io/eccode:"
REPLACED_BY = "http://purl.obolibrary.org/obo/IAO_0100001"
CLASS_IRI = "http://www.w3.org/2002/07/owl#Class"


@dataclass
class ClassEvidence:
    declared: bool = False
    values: set = field(default_factory=set)
    labels: set = field(default_factory=set)
    targets: set = field(default_factory=set)

    def observe(self, node):
        self.declared |= node.tag == OWL + "Class" or any(
            item.get(RDF + "resource") == CLASS_IRI for item in node.findall(RDF + "type")
        )
        self.values.update((d.text or "").strip() for d in node.findall(OWL + "deprecated"))
        if OWL + "deprecated" in node.attrib:
            self.values.add(node.get(OWL + "deprecated").strip())
        self.labels.update(label.text for label in node.findall(RDFS + "label") if label.text)
        if RDFS + "label" in node.attrib:
            self.labels.add(node.get(RDFS + "label"))
        self.targets.update(e.get(RDF + "resource") for e in node.findall(OBO + "IAO_0100001"))
        for rule in node.findall(RDFS + "subClassOf/" + OWL + "Restriction"):
            prop = rule.find(OWL + "onProperty")
            if prop is not None and prop.get(RDF + "resource") == REPLACED_BY:
                self.targets.update(e.get(RDF + "resource") for e in rule.findall(OWL + "someValuesFrom"))

    def metadata(self):
        positive = self.values & {"true", "1"}
        if self.values - {"true", "false", "1", "0"} or (positive and self.values & {"false", "0"}):
            raise ValueError("Invalid or inconsistent owl:deprecated value")
        return {
            "status": "deprecated" if positive else "present_without_deprecation",
            "labels": sorted(self.labels),
            "replacement_iris": sorted(t for t in self.targets if t),
        }


def rdf_descriptions(path, expected_sha):
    digest = hashlib.sha256()
    parser = ET.XMLPullParser(events=("start", "end"))
    depth = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            parser.feed(chunk)
            for event, node in parser.read_events():
                if event == "start":
                    depth += 1
                    continue
                if depth == 2:
                    yield node
                    node.clear()
                depth -= 1
    parser.close()
    if digest.hexdigest() != expected_sha:
        raise ValueError("EC authority digest mismatch")


def read_authority(path, expected_sha):
    subjects = defaultdict(ClassEvidence)
    versions = set()
    for node in rdf_descriptions(path, expected_sha):
        iri = node.get(RDF + "about", "")
        if iri.startswith(EC):
            subjects["EC:" + iri.removeprefix(EC)].observe(node)
        elif node.tag == OWL + "Ontology" or any(
            item.get(RDF + "resource") == "http://www.w3.org/2002/07/owl#Ontology"
            for item in node.findall(RDF + "type")
        ):
            versions.update(e.get(RDF + "resource") for e in node.findall(OWL + "versionIRI"))
    classes = {key: item.metadata() for key, item in subjects.items() if item.declared}
    if not classes or len(versions) != 1 or None in versions:
        raise ValueError("Expected named EC classes and one version IRI")
    return classes, versions.pop()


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
