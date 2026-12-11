"""Synthetic source identity and URI scope checks for the explicit dictionary route."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from project_gold_eco_registration_20261211 import ENVO, GOLD, NS, explicit_assertion  # noqa: E402


def fixture(*subjects):
    declarations = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in NS.items())
    return (f"<rdf:RDF {declarations}>" + "".join(subjects) + "</rdf:RDF>").encode()


def subject(target="00000001", predicate="exactMatch", name="Example site", iri=GOLD + "example"):
    return (f'<owl:Class rdf:about="{iri}"><rdfs:label>{name}</rdfs:label>'
            f'<skos:{predicate} rdf:resource="{ENVO}{target}"/></owl:Class>')


def test_same_subject_owns_label_and_exact_match():
    got = explicit_assertion(fixture(subject(), subject("00000002", name="Different site")),
                             "EXAMPLE SITE", "ENVO:00000001")
    assert got == {"label": "Example site", "subject_iri": GOLD + "example", "object_iri": ENVO + "00000001",
                   "predicate_iri": NS["skos"] + "exactMatch"}


@pytest.mark.parametrize("subjects", [
    [subject(predicate="closeMatch")], [subject(iri="https://example.org/site")],
    [subject("00000002"), subject(name="Other site")],
    [subject(), subject("00000002")], [subject(), subject()],
    [subject(), subject(predicate="relatedMatch", iri=GOLD + "second")],
    [subject(), f'<owl:Class rdf:about="{GOLD}second"><rdfs:label>Example site</rdfs:label></owl:Class>'],
    [subject().replace("owl:Class", "owl:Axiom")],
    [subject().replace("rdfs:label", "skos:altLabel")],
])
def test_ambiguous_or_differently_scoped_source(subjects):
    with pytest.raises(ValueError):
        explicit_assertion(fixture(*subjects), "Example site", "ENVO:00000001")
