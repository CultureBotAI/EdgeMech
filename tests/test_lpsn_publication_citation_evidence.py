"""Check endpoint and reference ownership in a publication-object citation append."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from lpsn_publication_citation_evidence_20261211 import (  # noqa: E402
    endpoint_fields,
    publication_roles,
    separate_references,
)


def example():
    release = dict(subject="lpsn:2", object="doi:10.1234/paper", publications="",
                   primary_knowledge_source="infores:lpsn", predicate="biolink:close_match", relation="skos:closeMatch")
    native = dict(id=2, publication_doi="10.1234/paper", lpsn_address="https://doi.org/10.83108/rn.2",
                  publication_pmid=None, has_publication_pmid=False, ijsem_list_doi=None, has_ijsem_list_doi=False)
    report = dict(record_resolution="no_explicit_locator", release_locators=[], strains=[], unresolved_release_inputs=[])
    return release, native, report


def test_publication_endpoint_keeps_its_native_field():
    roles = publication_roles(*example())
    assert roles["native_publication_field"] == "publication_doi"
    assert roles["direct_article_dois"] == []


@pytest.mark.parametrize("index,key,value", [
    (0, "object", "doi:10.83108/rn.2"), (0, "publications", "doi:10.1234/paper"),
    (1, "id", 2.0), (1, "id", 3), (1, "has_publication_pmid", 0), (1, "ijsem_list_doi", "10.1234/other"),
    (2, "release_locators", ["unaccounted"]),
])
def test_distinct_role_violation(index, key, value):
    source = example()
    source[index][key] = value
    with pytest.raises(ValueError):
        publication_roles(*source)


def test_separate_reference_preserves_both_coordinates():
    item = dict(raw_record_index=3, bacdive_id=7, reference_id="8", reference_pointer="/3/Reference/2",
                doi_pointer="/3/Reference/2/doi~1url", doi="10.1234/paper", source_role="reference_doi")
    assert separate_references([item], item["doi"])[0]["reference_id"] == "8"
    with pytest.raises(ValueError):
        separate_references([{**item, "doi_pointer": "/3/Reference/1/doi~1url"}], item["doi"])


@pytest.mark.parametrize("change", ["name", "id", "category", "byte_length"])
def test_projected_node_must_match_retained_bytes(change):
    identifier = "doi:10.1234/paper"
    fields = dict(id=identifier, category="biolink:Publication", name="Original name")
    fields.update({f"other{i}": "" for i in range(10)})
    text = "\t".join(fields.values()) + "\n"
    row = dict(fields=fields, row_text=text, row_sha256=hashlib.sha256(text.encode()).hexdigest(),
               byte_length=len(text.encode()))
    assert endpoint_fields(row, identifier)["name"] == "Original name"
    if change == "byte_length":
        row[change] -= 1
    else:
        fields[change] = ""
    with pytest.raises(ValueError):
        endpoint_fields(row, identifier)
