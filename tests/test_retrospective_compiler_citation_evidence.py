"""Verify a field's own numbered DOI separately from citations made by its compiler."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from retrospective_compiler_citation_evidence_20261211 import compiler_roles  # noqa: E402


def inputs():
    identity = (5, "original", "digest")
    triple = dict(zip(("ordinal", "occurrence_id", "row_sha256"), identity))
    field = "/2/section/field"
    paper = "10.1234/paper"
    literature = "/2/External links/literature/DOI"
    pointer = "/2/Reference/0"
    strict = dict(
        **triple,
        field_pointers=[field],
        bibliography_pointers=[literature],
        raw_record_index=2,
        source_route="shape_literal",
        tier="strict",
        dataset_row=65,
        dataset_article_cell=paper,
        article_doi=paper,
        bibliography_verified="present",
    )
    compiled = dict(
        **triple,
        field_pointers=[field],
        article_doi=paper,
        target_ids=["15"],
        ambiguous_local_binding=False,
        unsupported_id=False,
        ambiguous_same_record_dois=[],
        same_record_dois=[],
        other_record_only_dois=[paper],
        other_record_only_with_own_bibliography={paper: [literature]},
    )
    source = dict(
        record_pointer="/2",
        record_internal_field_reference_links=[
            dict(owner_pointer="/2/section", reference_id="9", ref_pointer="/2/section/@ref")
        ],
        doi_related_reference_entries=[
            dict(reference_id="9", contains_literal_doi=True, pointer=pointer)
        ],
        doi_occurrences=[
            dict(
                reference_id="9",
                role="reference_doi",
                reference_pointer=pointer,
                pointer=pointer + "/doi~1url",
                normalized_doi="10.1234/compiler",
            ),
            dict(
                reference_id=None, role="bibliography_doi", pointer=literature, normalized_doi=paper
            ),
        ],
    )
    external = [dict(raw_id=15, record_index=3, item="/3/Reference/0", doi_keys=[paper])]
    locators = dict(
        ordinal=5,
        publication=dict(doi=paper),
        source_roles=dict(
            field_reference=9,
            compiler_reference=15,
            figshare_v3_data_row=65,
            record_bibliography_pointer=literature,
        ),
    )
    return (
        dict(strains=[dict(records=[source])]),
        identity,
        [strict],
        [compiled],
        b"65\tx\t10.1234/paper\n",
        external,
        locators,
    )


def test_distinct_sources_are_preserved():
    roles = compiler_roles(*inputs())
    assert roles["direct_article_dois"] == ["10.1234/compiler"]
    assert roles["external_bibliography_doi"] == "10.1234/paper"
    assert roles["same_record_compiler_target_dois"] == []


@pytest.mark.parametrize(
    "change",
    [
        "immediate",
        "coherent_swap",
        "typed_id",
        "other_original",
        "cross_reference",
        "outside",
        "outside_leaf",
        "dataset",
    ],
)
def test_another_numbered_entry_or_source_cannot_substitute(change):
    report, ident, strict, compiled, dataset, external, locators = inputs()
    if change == "immediate":
        report["strains"][0]["records"][0]["doi_occurrences"][0]["reference_pointer"] = (
            "/2/Reference/3"
        )
    elif change == "coherent_swap":
        source = report["strains"][0]["records"][0]
        source["doi_related_reference_entries"][0]["pointer"] = "/99/Reference/0"
        source["doi_occurrences"][0].update(
            reference_pointer="/99/Reference/0", pointer="/99/Reference/0/doi~1url"
        )
    elif change == "typed_id":
        locators["source_roles"]["field_reference"] = 9.0
    elif change == "other_original":
        locators["ordinal"] = 7
    elif change == "cross_reference":
        compiled[0]["target_ids"] = ["90"]
    elif change == "outside":
        external[0]["item"] = "/2/Reference/0"
    elif change == "outside_leaf":
        external[0]["item"] += "/doi~1url"
    else:
        dataset = b"65\tx\t10.1234/another\n"
    with pytest.raises(ValueError):
        compiler_roles(report, ident, strict, compiled, dataset, external, locators)
