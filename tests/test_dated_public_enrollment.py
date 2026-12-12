"""Regress separate operator enrollments, source-result counts and mapping annotations."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_gold_mapping_citation_20261212 import gold_context
from enroll_bounded_public_metadata_20261212 import check_dated_registrations, check_runtime_inputs


def test_older_enrollment_and_new_scientific_case_must_differ():
    entries = []
    for pos in range(10):
        pin = {"path": f"/original/{pos}", "bytes": 123, "sha256": "a" * 64}
        read_pin = {**pin, "path": f"/reopened/{pos}"}
        if pos < 3:
            visibility = "PUBLIC_STATUS_ONLY"
            status = (
                "REGISTERED_TASK142_CENSUS757_SNAPSHOT",
                "REGISTERED_DATED_SCHEDULING757_COMPARISON",
                "REGISTERED_DATED_SOURCE_PREDICATE757_SCOPE",
            )[pos]
            registered = dict(
                owner="census",
                visibility=visibility,
                status=status,
                increments=dict(
                    new_scientific_assessments=0,
                    formal_credit=0,
                    production_credit=0,
                    live_scheduling_changes=0,
                    source_acquisition=0,
                ),
            )
            reopened = dict(
                owner="census",
                visibility=visibility,
                status="WHOLE_SAVED_PUBLIC_UPTAKE_REOPENED",
                target=pin,
            )
        else:
            registered = dict(
                owner="catalogue",
                visibility="PUBLIC",
                counts={"positions": 4},
                status="REGISTERED_BOUNDED_SAVED_METADATA",
                registered_utc="2026-12-12T10:30:00Z",
                manifest={"sha256": "b" * 64},
            )
            reopened = dict(
                owner="same catalogue",
                visibility="PUBLIC",
                counts=registered["counts"],
                status="WHOLE_SAVED_OWNER_READBACK_PASS",
                registered_utc=registered["registered_utc"],
                registration_disposition=registered["status"],
                manifest_sha256="b" * 64,
                uptake={**pin, "path": str(pos)},
            )
        entries.extend(
            [{"pin": pin, "receipt": registered}, {"pin": read_pin, "receipt": reopened}]
        )
    entries[0]["receipt"]["counts"] = dict(
        distinct_eligible=10, authored=4, newly_enrolled_existing_completion=18
    )
    owner = dict(
        operator_registrations=entries,
        operator_scopes_by_owner={"224": 3, "321": 7},
        dated_operator_snapshot=dict(census=10, authored=4, new_case_included=False),
    )
    assert check_dated_registrations(owner, 19) == 18
    with pytest.raises(ValueError, match="conflates"):
        check_dated_registrations(owner, 18)
    entries[1]["receipt"]["target"] = entries[2]["pin"]
    with pytest.raises(ValueError, match="target"):
        check_dated_registrations(owner, 19)


def test_one_source_call_can_return_multiple_results():
    raw = b"first\nsecond\n"
    first = "2026-12-12T10:30:00Z"
    runtime = dict(
        input_sha256={"file": hashlib.sha256(raw).hexdigest()},
        chronology={"source_results_utc": [first]},
        source_delivery=dict(
            whole_files=1,
            bytes=len(raw),
            exact_original_delivery=True,
            truncated=False,
            paper_access=False,
            abstract_access=False,
            original_source_returns=2,
        ),
    )
    case = dict(
        reading_extent={
            "assessor": dict(
                source_call_count=1,
                source_command_result_count=2,
                first_whole_source_result_utc=first,
                last_whole_source_result_utc=first,
                total_original_lines=2,
            )
        }
    )
    check_runtime_inputs(case, runtime, {"neutral/file": raw}, combined=True)
    runtime["source_delivery"]["original_source_returns"] = 1
    with pytest.raises(ValueError, match="source_command_result_count"):
        check_runtime_inputs(case, runtime, {"neutral/file": raw}, combined=True)


def test_mapping_must_match_its_endpoint_and_any_annotations_are_visible():
    producer = (
        b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"
        b"gold.ecosystem:1\tbiolink:exact_match\tENVO:123\tskos:exactMatch\tinfores:gold\t\n"
    )
    header, row = producer.splitlines()
    release = (
        header
        + b"\tsource_citation\tsource_citation_base64\tprego_evidence\tprego_evidence_url\n"
        + row
        + b"\t\t\t\t\n"
    )
    digest = hashlib.sha256(release.splitlines(keepends=True)[1]).hexdigest()
    target = "http://purl.obolibrary.org/obo/ENVO_123"
    statement = dict(
        release_row_sha256=digest,
        label="Example",
        subject_iri="urn:example",
        object_iri=target,
        predicate_iri="http://www.w3.org/2004/02/skos/core#exactMatch",
    )
    xml = (
        f'<owl:Class rdf:about="urn:example"><rdfs:label>Example</rdfs:label><rdfs:subClassOf/>'
        f'<skos:inScheme/><skos:exactMatch rdf:resource="{target}"/></owl:Class>'
    ).encode()
    files = {
        "neutral/RELEASE.tsv": release,
        "neutral/PRODUCER.tsv": producer,
        "neutral/GOLD-NODE.tsv": b"id\tname\tprovided_by\ngold.ecosystem:1\tExample\tinfores:gold\n",
        "neutral/ENVO-NODE.tsv": b"id\tname\nENVO:123\tExample\n",
        "neutral/GOLD-ASSERTION.json": json.dumps(statement).encode(),
        "neutral/GOLD-CLASS.xml.txt": xml,
    }
    assert gold_context(files, {"row_sha256": digest})["supplied_mapping_article_identifiers"] == []
    files["neutral/GOLD-CLASS.xml.txt"] = xml.replace(b"ENVO_123", b"ENVO_124")
    with pytest.raises(ValueError, match="target"):
        gold_context(files, {"row_sha256": digest})
    files["neutral/GOLD-CLASS.xml.txt"] = xml.replace(
        b"</owl:Class>", b"<rdfs:comment>citation</rdfs:comment></owl:Class>"
    )
    with pytest.raises(ValueError, match="annotations"):
        gold_context(files, {"row_sha256": digest})
