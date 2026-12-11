"""Check numbered-reference ownership and input cardinality for the bibliographic appender."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import append_bibliographic_census_case_20261211 as appender
from append_bibliographic_census_case_20261211 import (
    authored_enrollment,
    field_evidence,
    uncited_molecule,
)


def test_ordinal_only_disposition_is_bound_to_physical_projection(monkeypatch, tmp_path):
    final_pin = "a" * 64
    contract = dict(
        public_return_profile="finite_prior",
        task=1,
        ordinal=2,
        public_final_sha256=final_pin,
        physical_pilot_sha256="b" * 64,
        public_addendum_sha256="c" * 64,
        corroboration_section="earlier_case",
    )
    addendum = {"earlier_case": {"existing_public_completion": {"sha256": final_pin}}}
    case = dict(
        original=2,
        visibility="PUBLIC",
        record_type="explicitly_public_finite_ordinary_completion_disposition",
        ordinary_completion=dict(
            status="COMPLETE_WITH_SOURCE_AND_LITERATURE_LIMITS",
            finite_original_count=1,
            assessed_axes=6,
            required_detail_fields=19,
        ),
        outer_execution={"exit_code": 0},
        native_completion={"saved_final_and_native_response_equal": True},
        exact_pins={
            k: str(i) * 64
            for i, k in enumerate(
                (
                    "assessment_sha256",
                    "native_final_sha256",
                    "accepted_source_review_sha256",
                    "independent_native_output_linkage_review_sha256",
                ),
                1,
            )
        },
        source_access_and_limits={"m5_abstract_text_read": False},
    )
    identity = dict(ordinal=2, occurrence_id="local-example", row_sha256="d" * 64)
    runtime = {
        **case,
        "role": "authored",
        "physical_identity": identity,
        "source_extent_by_reader": case["source_access_and_limits"],
    }
    data = {"contract": contract, "runtime": runtime, "addendum": addendum}
    monkeypatch.setattr(
        appender, "pinned", lambda _, entry: json.dumps(data[entry["path"]]).encode()
    )
    files = {
        "enrollment_contract": {"path": "contract"},
        "public_runtime": {"path": "runtime"},
        "public_addendum": {"path": "addendum", "sha256": "c" * 64},
        "physical_pilot": {"sha256": "b" * 64},
        "public_final": {"sha256": final_pin},
    }
    doc = {"task": 1, "files": files}
    assert appender.prior_case_identity(case, doc, tmp_path) == (2, "local-example", "d" * 64)
    identity["ordinal"] = 3
    with pytest.raises(ValueError, match="Prior public result"):
        appender.prior_case_identity(case, doc, tmp_path)
    identity["ordinal"] = 2
    case["outer_execution"]["exit_code"] = False
    with pytest.raises(ValueError, match="Prior ordinary result"):
        appender.prior_case_identity(case, doc, tmp_path)


def test_accession_pointer_and_item_fields_before_treating_citation_as_absent():
    pointer = "/molecules/1/identifier"
    item = {"identifier": "example", "database": "insdc-nucleotide", "kind": "example kind"}
    native = {
        "molecules": [{**item, "identifier": "different"}, item],
        "identifier_item_fields": list(item),
        "publication_doi": "10.1234/taxon",
    }
    field = {"pointer": pointer, "extra_fields": [], "item_citation_extent": "no_citation_field"}
    row = {"source_fields": [field], "accession": "example"}
    assert uncited_molecule(row, native) == (pointer, item)
    field["pointer"] = "/molecules/0/identifier"
    with pytest.raises(ValueError, match="Native accession"):
        uncited_molecule(row, native)
    field["pointer"] = pointer
    item["publication_doi"] = "10.1234/immediate"
    native["identifier_item_fields"] = list(item)
    with pytest.raises(ValueError, match="citation-field set"):
        uncited_molecule(row, native)


def test_numbered_reference_ownership_is_checked_against_the_lookup(tmp_path):
    def pin(name, value):
        data = json.dumps(value).encode()
        (tmp_path / name).write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    doi = "10.1234/example"
    field = "/4/field"
    owner = "/4/Reference/0"
    article = "/4/Reference/1"
    identity = (11, "occurrence-example", "a" * 64)
    field_map = {
        "ordinal": identity[0],
        "occurrence_id": identity[1],
        "row_sha256": identity[2],
        "bacdive_id": 2,
        "field_status": "unique_reference_items",
        "record_identity": "unique_record",
        "field_pointers": [field],
        "field_to_reference_item_and_doi": [[field, owner, None]],
        "direct_dois": [],
    }
    native = {
        "source_array_index": 4,
        "bacdive_id": 2,
        "field": field,
        "owner": 23,
        "refs": [
            {"index": 0, "id": 23, "literal": "https://example.com/catalog/25"},
            {"index": 1, "id": 45, "literal": doi},
        ],
    }
    spec = {
        "native": {
            "field_pointer": ["field"],
            "owner_reference_id": ["owner"],
            "numbered_items": ["refs"],
            "contextual_reference_id": 45,
        },
        "files": {
            "field_map": pin("map", field_map),
            "native_field": pin("native", native),
            "contextual_bibliography": pin(
                "bibliography", {"pointer": "/4/literature", "doi": doi, "pmid": "123"}
            ),
        },
    }
    numbered = {
        "role": "reference_doi",
        "reference_pointer": article,
        "reference_id": "45",
        "pointer": article + "/doi~1url",
        "normalized_doi": doi,
    }
    mentions = [
        numbered,
        {"role": "bibliography_doi", "pointer": "/4/literature/DOI", "normalized_doi": doi},
        {"role": "text_candidate"},
    ]
    record = {"record_pointer": "/4", "doi_occurrences": mentions}
    report = {"strains": [{"bacdive_id": 2, "records": [record]}]}
    assert field_evidence(spec, tmp_path, report, identity)["direct_article_dois"] == []
    for key, value in (("reference_pointer", owner), ("reference_id", "23")):
        mentions.append(dict(numbered, **{key: value}))
        with pytest.raises(ValueError, match="direct DOI"):
            field_evidence(spec, tmp_path, report, identity)
        mentions.pop()
    numbered["reference_id"] = "99"
    with pytest.raises(ValueError, match="Separate reference"):
        field_evidence(spec, tmp_path, report, identity)


def test_authored_enrollment_rejects_duplicate_lines():
    single = b"1\toccurrence\trow-hash\n"
    assert authored_enrollment(single, 1) == {("1", "occurrence", "row-hash")}
    with pytest.raises(ValueError, match="row count"):
        authored_enrollment(single * 2, 1)
