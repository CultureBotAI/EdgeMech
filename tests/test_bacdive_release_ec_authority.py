"""Exercise explicit deprecation and an ambiguous replacement in a frozen release."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_bacdive_release_ec_authority as reader  # noqa: E402


def test_release_authority_preserves_unknowns_and_alternative_targets(tmp_path, monkeypatch):
    authority = tmp_path / "ec.owl"
    authority.write_text(f"""<rdf:RDF xmlns:rdf="{reader.RDF}" xmlns:owl="{reader.OWL}"
      xmlns:rdfs="{reader.RDFS}" xmlns:obo="http://purl.obolibrary.org/obo/">
      <owl:Ontology><owl:versionIRI rdf:resource="v1"/></owl:Ontology>
      <rdf:Description rdf:about="{reader.EC}1"><rdf:type rdf:resource="{reader.OWL.Class}"/></rdf:Description>
      <rdf:Description rdf:about="{reader.EC}1">
        <owl:deprecated>1</owl:deprecated>
        <obo:IAO_0100001 rdf:resource="{reader.EC}2"/>
        <rdfs:subClassOf><owl:Restriction>
          <owl:onProperty rdf:resource="{reader.REPLACED_BY}"/>
          <owl:someValuesFrom rdf:resource="{reader.EC}3"/>
        </owl:Restriction></rdfs:subClassOf>
      </rdf:Description>
      <owl:Class rdf:about="{reader.EC}2"><rdfs:label>active</rdfs:label></owl:Class>
      </rdf:RDF>""")
    release = tmp_path / "edges.tsv"
    release.write_text(
        "subject\tpredicate\tobject\tprimary_knowledge_source\n"
        "a\tplus\tEC:1\tinfores:bacdive\n"
        "b\tminus\tEC:1\tinfores:bacdive\n"
        "a\tother\tEC:1\tinfores:elsewhere\n"
        "EC:1\tother\tX\tinfores:bacdive\n"
        "a\tplus\tEC:2\tinfores:bacdive\n"
        "a\tplus\tEC:3\tinfores:bacdive\n"
    )
    out = tmp_path / "full.json"
    args = ["reader", "--release", str(release), "--authority", str(authority),
            "--release-sha256", hashlib.sha256(release.read_bytes()).hexdigest(),
            "--authority-sha256", hashlib.sha256(authority.read_bytes()).hexdigest(),
            "--output", str(out)]
    monkeypatch.setattr(sys, "argv", args)
    reader.main()
    full = json.loads(out.read_text())
    first, active, missing = full["objects"]
    assert full["physical_population"] == 6
    assert first["predicates"] == {"plus": 1, "minus": 1}
    assert first["status"] == "deprecated"
    assert first["replacement_iris"] == [reader.EC + "2", reader.EC + "3"]
    assert active["status"] == "present_without_deprecation"
    assert missing["status"] == "absent"
    with pytest.raises(ValueError, match="authority digest"):
        reader.read_authority(authority, "wrong")


def test_referenced_restrictions_join_their_own_named_targets(tmp_path):
    authority = tmp_path / "split.owl"
    authority.write_text(f"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
      xmlns:owl="http://www.w3.org/2002/07/owl#" xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">
      <owl:Ontology><owl:versionIRI rdf:resource="urn:version:1"/></owl:Ontology>
      <rdf:Description rdf:nodeID="first"><owl:someValuesFrom rdf:resource="{reader.EC}2"/></rdf:Description>
      <owl:Class rdf:about="{reader.EC}1">
        <rdfs:subClassOf rdf:nodeID="first"/><rdfs:subClassOf rdf:nodeID="other"/>
      </owl:Class>
      <rdf:Description rdf:nodeID="first">
        <rdf:type rdf:resource="http://www.w3.org/2002/07/owl#Restriction"/>
        <owl:onProperty rdf:resource="{reader.REPLACED_BY}"/>
      </rdf:Description>
      <owl:Restriction rdf:nodeID="other">
        <owl:onProperty rdf:resource="urn:different:property"/><owl:someValuesFrom rdf:resource="{reader.EC}3"/>
      </owl:Restriction>
      <owl:Restriction rdf:nodeID="unlinked">
        <owl:onProperty rdf:resource="{reader.REPLACED_BY}"/><owl:someValuesFrom rdf:resource="{reader.EC}4"/>
      </owl:Restriction>
    </rdf:RDF>""")
    classes, version = reader.read_authority(authority, hashlib.sha256(authority.read_bytes()).hexdigest())
    assert version == "urn:version:1"
    assert classes["EC:1"]["replacement_iris"] == [reader.EC + "2"]
