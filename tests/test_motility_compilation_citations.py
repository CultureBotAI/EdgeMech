"""Regression checks for the motility-to-compilation citation trace, 2026-12-10."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import trace_motility_compilation_citations_20261210 as trace  # noqa: E402

ARTICLE = "10.1234/test"
ENTRY = {"ordinal": 1, "row_sha256": "ab", "occurrence_id": "example", "sign": "yes"}


@pytest.mark.parametrize("sign,raw_value,doi,status,lead", [
    ("yes", "motile", ARTICLE, "same_sign", ARTICLE),
    ("yes", "motile, but unspecified structure", ARTICLE, "same_sign", ARTICLE),
    ("no", "motile, but unspecified structure", ARTICLE, "opposite_sign", None),
    ("yes", "gliding", ARTICLE, "named_movement_mode", None),
    ("no", "gliding", ARTICLE, "opposite_movement_mode", None),
    ("yes", "flagella", ARTICLE, "structure_only", None),
    ("no", "axial filament", ARTICLE, "structure_only", None),
    ("no", "non-motile", ARTICLE, "same_sign", ARTICLE),
    ("yes", "non-motile", ARTICLE, "opposite_sign", None),
    ("no", "motile", ARTICLE, "opposite_sign", None),
    ("no", "unknown", ARTICLE, "missing_or_other_motility", None),
    ("no", "", ARTICLE, "missing_or_other_motility", None),
    ("no", "non-motile", trace.COMPILATION, "same_sign", None),
    ("no", "non-motile", "incorrect doi", "same_sign", None),
])
def test_only_resolved_same_sign_row_yields_a_primary_lead(sign, raw_value, doi, status, lead):
    table = SimpleNamespace(rows={20: {"motility": raw_value, "article doi": doi}})
    row = trace.joined_row(ENTRY | {"sign": sign}, 10, [], {},
                           ("literal_identity", [], {"dataset_row": 20}), table,
                           [{"normalized_doi": ARTICLE, "role": "bibliography_doi"}])
    assert (row["comparison"], row["same_sign_article_lead"]) == (status, lead)
    assert bool(row["raw_mentions_for_identity_linked_article"]) == (doi == ARTICLE)


def test_competing_sources_expose_only_candidate_row_numbers():
    resolved = ("competing_compilation_rows", [{"data_row": 8}, {"data_row": 10}], None)
    row = trace.joined_row(ENTRY, 4, [], {}, resolved, SimpleNamespace(rows={}), [])
    assert row["candidate_dataset_rows"] == [8, 10]
    assert row["identity_linked_doi"] is row["same_sign_article_lead"] is None
    assert row["comparison"] == "unresolved_identity"


def test_verify_bibliographic_role_and_token_at_its_actual_raw_pointer(monkeypatch):
    bib = {"DOI": ARTICLE}
    record = {"External links": {"literature": [bib], "unrelated": {"literature": [bib]}},
              "Reference": [{"doi/url": ARTICLE, "another": ARTICLE}]}
    monkeypatch.setattr(trace, "iter_records", lambda path: [(3, record)])
    member = {"role": "bibliography_doi", "pointer": "/3/External links/literature/0/DOI",
              "reference_pointer": None, "raw_token": ARTICLE,
              "normalized_doi": ARTICLE, "start_char": 0, "end_char": len(ARTICLE)}

    def check(item):
        trace.verify_mentions(None, [{"raw_index": 3, "raw_mentions_for_identity_linked_article": [item]}])

    check(member)
    with pytest.raises(ValueError, match="bibliography witness"):
        check(member | {"pointer": "/3/External links/unrelated/literature/0/DOI"})
    with pytest.raises(ValueError, match="DOI occurrence"):
        check(member | {"normalized_doi": "10.9999/other"})
    with pytest.raises(ValueError, match="escapes"):
        check(member | {"pointer": "/6/External links/literature/0/DOI"})
    ref = member | {"role": "reference_doi", "pointer": "/3/Reference/0/doi~1url", "reference_pointer": "/3/Reference/0"}
    check(ref)
    with pytest.raises(ValueError, match="owner differs"):
        check(ref | {"pointer": "/3/Reference/0/another"})


def test_summary_preserves_opposite_and_unknown_separately_from_bibliographic_support():
    def sample(sign, lead=None, refs=()):
        return {"comparison": sign, "raw_index": 1, "raw_sign": "no", "same_sign_article_lead": lead,
                "qualified_dataset_row": 1, "dataset_motility": "non-motile", "identity_linked_doi": lead,
                "identity_status": "literal_identity", "raw_mentions_for_identity_linked_article": [{"role": r} for r in refs]}

    result = trace.summarize([sample("same_sign", ARTICLE, ["bibliography_doi", "reference_doi"]),
                              sample("same_sign", ARTICLE), sample("same_sign"), sample("opposite_sign"),
                              sample("missing_or_other_motility")])
    assert (result["same_sign_article_leads"], result["same_sign_article_keys"]) == (2, 1)
    assert result["same_sign_without_usable_article_doi"] == 1
    assert result["comparison"]["opposite_sign"] == result["comparison"]["missing_or_other_motility"] == 1
    assert result["raw_roles_for_same_sign_leads"] == {"bibliography_doi+reference_doi": 1,
                                                       "absent_from_this_raw_record": 1}
