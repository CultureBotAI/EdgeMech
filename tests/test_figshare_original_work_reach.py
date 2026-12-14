"""Check that competing citations and native overlaps keep their separate roles."""

import importlib
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest


@pytest.fixture
def reach(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("figshare_original_work_reach_20261214")


def test_work_counts_include_only_new_pairs(reach, monkeypatch, tmp_path):
    baseline = [
        {
            "publication_work": "paper",
            "compiler_originals": "10",
            "native_context_originals": "8",
            "union_originals": "12",
        }
    ]
    monkeypatch.setattr(reach, "rows", lambda path: iter(baseline))
    # Cited and independently identified on the same original. Already added at 1144.
    pairs = [
        (1, "one", "hash1", "paper", 3, "matched", 1, 1, 0, "90", 0, 1, "0"),
        # Independently identified replacement. This physical pair already exists natively.
        (2, "two", "hash2", "paper", 4, "different", 0, 1, 0, "101", 0, 0, "0"),
        # Printed only, absent from earlier routes.
        (3, "three", "hash3", "paper", 5, "different", 1, 0, 0, "", 0, 0, "0"),
        (4, "four", "hash4", "paper", 6, "open", 0, 0, 1, "", 0, 0, ""),
    ]
    header, values = reach.work_rows(tmp_path, pairs, {(1, "one", "hash1", "paper"): True})
    assert dict(zip(header, values, strict=True)) == {
        "work": "paper",
        "native_originals": "8",
        "compiler_1137": 10,
        "compiler_1144": 11,
        "native_or_compiler_1144": 12,
        "figshare_cited": 2,
        "figshare_identified": 2,
        "figshare_both_roles": 1,
        "figshare_candidate_only": 1,
        "additional_source_pairs_since_1144": 2,
        "additional_union_pairs_since_1144": 1,
        "all_source_pairs_1188": 13,
        "native_or_source_pairs_1188": 13,
    }


def test_shared_work_rejects_conflicting_native_evidence(reach):
    row = {
        "ordinal": "2",
        "occurrence_id": "two",
        "row_sha256": "hash2",
        "dataset_row": "4",
        "interpretation": "matched",
        "dataset_citation_work": "paper",
        "independently_identified_article_work": "paper",
        "candidate_only": "",
        "citation_native_lines": "90",
        "citation_field_qualified": "0",
        "citation_prior_compiler_routes": "",
        "identified_native_lines": "91",
        "identified_field_qualified": "0",
        "identified_prior_compiler_routes": "",
    }
    with pytest.raises(ValueError, match="Conflicting evidence"):
        list(reach.audited_pairs([row], {}, {}, 2))


def test_strain_comparison_rejects_different_native_field(reach, monkeypatch, tmp_path):
    common = {
        "ordinal": "1",
        "occurrence_id": "one",
        "row_sha256": "hash1",
        "family": "shape",
        "compiler_work": "compiler",
        "compiler_qualified": "1",
        "compiler_conditional": "0",
    }
    old = dict(common, bacdive_ids="123", field_pointers="/selected")
    addition = dict(common, bacdive_id="123", field_pointers="/other")
    inputs = {tmp_path / reach.SHEET: [old], tmp_path / reach.TYPE_ALIASES: [addition]}
    monkeypatch.setattr(reach, "rows", lambda path: iter(inputs[path]))
    with pytest.raises(ValueError, match="Different source or phenotype field"):
        list(reach.integrated_sheet(tmp_path, [reach.TYPE_ALIASES]))
    assert list(reach.integrated_sheet(tmp_path, [])) == [old]


def test_two_panels_cannot_replace_the_same_original(reach, monkeypatch, tmp_path):
    entry = {"ordinal": "1", "occurrence_id": "one", "row_sha256": "hash1"}
    monkeypatch.setattr(reach, "rows", lambda path: iter([entry]))
    with pytest.raises(ValueError, match="Repeated strain evidence"):
        list(reach.integrated_sheet(tmp_path, ["first", "second"]))


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ([], []),
        (["--include-type-aliases"], ["alias"]),
        (["--all-strain-panels"], ["alias", "earlier"]),
        (["--strain-panels-through-1191"], ["alias", "earlier", "later"]),
        (["--include-antarctic-type-series"], ["alias", "earlier", "later", "series"]),
    ],
)
def test_cli_authenticates_only_the_requested_panels(
    reach, monkeypatch, tmp_path, options, expected
):
    monkeypatch.setattr(reach, "INPUTS", {"worksheet": "source-digest"})
    monkeypatch.setattr(reach, "TYPE_ALIASES", "alias")
    monkeypatch.setattr(reach, "TYPE_ALIAS_SHA", "alias-digest")
    monkeypatch.setattr(
        reach, "ALL_STRAIN_PANELS", {"alias": "alias-digest", "earlier": "earlier-digest"}
    )
    monkeypatch.setattr(reach, "PAIRED_TYPE_STUDIES", {"later": "later-digest"})
    monkeypatch.setattr(reach, "ANTARCTIC_TYPE_SERIES", {"series": "series-digest"})

    @contextmanager
    def verify_inputs(root, pins):
        assert root == tmp_path
        assert pins == {
            "worksheet": "source-digest",
            **{name: f"{name}-digest" for name in expected},
        }
        yield root

    def read_sheet(root, selected):
        assert root == tmp_path
        assert list(selected) == expected
        yield {"ordinal": "1"}

    monkeypatch.setattr(reach, "verified_sources", verify_inputs)
    monkeypatch.setattr(reach, "integrated_sheet", read_sheet)
    monkeypatch.setattr(
        sys, "argv", ["reach", "--evidence", str(tmp_path), "--worksheet", *options]
    )
    reach.main()


def test_reconstructed_type_citation_preserves_printed_cell(reach):
    row = {
        "deposited_article_cell": "10.5555/ab12",
        "dataset_citation_work": "10.5555/ab.12",
        "independently_identified_article_work": "10.5555/ab.12",
        "whole_cell_roster_work": "10.5555/ab.12",
    }
    evidence = {"printed_doi_roster_work": "", "citation_interpretation": "reconstructed_spelling"}
    corrected = reach.type_series_article(row, evidence)
    assert corrected["deposited_article_cell"] == "10.5555/ab12"
    assert corrected["whole_cell_roster_work"] == ""
    assert corrected["dataset_citation_work"] == "10.5555/ab.12"
    assert corrected["interpretation"] == "reconstructed_spelling"
    with pytest.raises(ValueError, match="distinct, unmatched"):
        reach.type_series_article(row, {**evidence, "printed_doi_roster_work": "10.5555/ab12"})


def test_printed_type_citation_requires_its_own_roster_work(reach):
    row = dict(
        deposited_article_cell=" 10.5555/AB.12 ",
        dataset_citation_work="10.5555/ab.12",
        independently_identified_article_work="10.5555/ab.12",
    )
    evidence = dict(
        printed_doi_roster_work="10.5555/ab.12",
        citation_interpretation="printed_doi_and_type_article_corroborated",
    )
    assert reach.type_series_article(row, evidence)["whole_cell_roster_work"] == "10.5555/ab.12"
    with pytest.raises(ValueError, match="roster match disagree"):
        reach.type_series_article(row, {**evidence, "printed_doi_roster_work": ""})
