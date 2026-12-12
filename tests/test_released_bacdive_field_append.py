"""Check that a same-record bibliography DOI cannot supply an immediate field binding."""

import copy
import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize("nested_in_scope", [True, False])
def test_rejects_overlap_before_reading_or_writing_packet(tmp_path, monkeypatch, nested_in_scope):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    module = importlib.import_module("append_released_bacdive_field_20261212")
    scope = tmp_path / "selected-review-scope-v1"
    scope.mkdir()
    out = scope / "out" if nested_in_scope else tmp_path / "out"
    out.mkdir()
    if not nested_in_scope:
        (out / "lookups").symlink_to(scope, target_is_directory=True)
    profile = tmp_path / "profile.json"
    profile.write_text(
        json.dumps(
            {
                "physical": "physical",
                "source": "source",
                "previous": "before",
                "work_table": "work.tsv.gz",
                "out": str(out.relative_to(tmp_path)),
            }
        )
    )
    args = SimpleNamespace(root=tmp_path, profile=profile, sha256=module.sha(profile.read_bytes()))
    with pytest.raises(ValueError):
        module.run(args)


def test_direct_ledger_uses_only_distinct_bindings_on_prior_authored_cases(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    module = importlib.import_module("append_released_bacdive_field_20261212")
    prior = [
        {"ordinal": 1, "census_role": "authored_and_historical"},
        {"ordinal": 2, "census_role": "historical_only"},
    ]
    assert module.previous_bindings(b"1\tdoi\twork\n", prior) == [("1", "doi", "work")]
    for invalid in (b"2\tdoi\twork\n", b"3\tdoi\twork\n", b"1\tdoi\twork\n" * 2):
        with pytest.raises(ValueError, match="predecessor authored"):
            module.previous_bindings(invalid, prior)


def test_field_citation_requires_its_own_numbered_reference(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    module = importlib.import_module("append_released_bacdive_field_20261212")
    doi = "10.1234/test"
    field_path = "/3/Physiology and metabolism/metabolite utilization/1"
    ref_path = "/3/Reference/2"
    ident = {"ordinal": 5, "occurrence_id": "occ5", "row_sha256": "pinned"}
    numbered = dict(
        role="reference_doi", pointer=ref_path + "/doi~1url", reference_id="11", normalized_doi=doi
    )
    bib = dict(
        role="bibliography_doi", pointer="/3/External links/literature/0/DOI", normalized_doi=doi
    )
    record = dict(
        record_pointer="/3",
        doi_occurrences=[bib, numbered],
        record_internal_field_reference_links=[
            dict(owner_pointer=field_path, ref_pointer=field_path + "/@ref", reference_id="11")
        ],
    )
    report = dict(**ident, strains=[dict(bacdive_id=9, records=[record])])
    field = dict(
        entry_pointer=field_path,
        reference_pointer=ref_path,
        entry={"@ref": 11, "Chebi-ID": 19},
        bacdive_id=9,
        record_index=3,
        reference={"@id": 11, "doi/url": doi, "pubmed": 990},
    )
    producer = b"kgmicrobe.strain:bacdive_9\trelation\tCHEBI:19\tdata\n"
    release_row = producer.replace(b"data", b"release data")
    owner = dict(
        citation_items={
            ref_path: dict(
                role="reference_doi",
                dois=[[ref_path + "/doi~1url", doi, doi]],
                pmids={ref_path + "/pubmed": [990, "990"]},
            )
        },
        raw_record_index=3,
        original=dict(
            **ident,
            source_class="unique_entry",
            producer=[[17, module.sha(producer)]],
            candidates=[
                dict(
                    source="entry",
                    doi=[doi],
                    pmid=["990"],
                    position=[2, 1, 3],
                    reference_bindings=[dict(reference_id="11", candidate_items=[ref_path])],
                )
            ],
        ),
    )
    release = [dict(field="publications", kind="doi", key=doi)]
    assert (
        module.owned_citation(report, field, owner, release, producer, release_row)["literal_doi"]
        == doi
    )
    lost_numbered = copy.deepcopy(report)
    lost_numbered["strains"][0]["records"][0]["doi_occurrences"] = [bib]
    with pytest.raises(ValueError):
        module.owned_citation(lost_numbered, field, owner, release, producer, release_row)
    with pytest.raises(ValueError):
        module.owned_citation(
            report, field, owner, release, producer, release_row.replace(b"CHEBI:19", b"CHEBI:99")
        )
    different_pmid = copy.deepcopy(owner)
    different_pmid["citation_items"][ref_path]["pmids"] = {ref_path + "/pubmed": [991, "991"]}
    with pytest.raises(ValueError):
        module.owned_citation(report, field, different_pmid, release, producer, release_row)
