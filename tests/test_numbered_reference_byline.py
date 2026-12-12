import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_numbered_reference_byline_20261212")


def test_exact_numbered_byline_and_record_local_bibliography(audit):
    target = {"@id": 1, "authors": audit.BYLINE, "doi/url": "https://doi.org/10.1234/EX"}
    bib = {"DOI": "10.1234/ex", "authors": "Other A", "Pubmed-ID": "1"}

    def raw(number, refs, literature):
        return {
            "General": {"BacDive-ID": number},
            "Reference": refs,
            "External links": {"literature": literature},
        }

    numbered, bibliographies, counts = audit.native_items(
        [
            raw(
                10,
                [target, {**target, "authors": audit.BYLINE + " "}],
                [bib, {"DOI": "10.9999/sibling", "authors": audit.BYLINE}],
            ),
            raw(11, {**target, "doi/url": None}, {}),
            raw(12, [], bib),
        ],
        False,
    )
    assert list(numbered) == ["10.1234/ex", None]
    assert counts == {"records": 3, "numbered_items": 3, "numbered_with_author_text": 3}
    assert [r["pointer"] for r in numbered["10.1234/ex"]] == ["/0/Reference/0"]
    assert numbered[None][0]["pointer"] == "/1/Reference"
    proof = {"pmid": "1", "names": [], "authors": "Other A."}
    row = audit.work_row("10.1234/ex", numbered["10.1234/ex"], bibliographies, [proof])
    assert row["med_comparison"] == row["bibliography_comparison"] == "different_display"
    assert row["bibliography_items"] == 1
    assert row["bibliography_evidence"][0]["matches_med_display"] is True
    assert row["bibliography_evidence"][0]["pointer"] == "/0/External links/literature/0"


def test_missing_and_conflicting_identifiers_keep_their_owner(audit):
    records = [{"record": "/1"}]
    bib = {
        "/1": [
            {"doi_raw": None, "pmid_raw": 3, "authors": None},
            {"doi_raw": "10.9999/y", "pmid_raw": 3, "authors": audit.BYLINE},
        ]
    }
    row = audit.work_row("10.1234/ex", records, bib, [{"pmid": "3", "names": [], "authors": None}])
    assert row["bibliography_items"] == 1
    assert row["med_comparison"] == row["bibliography_comparison"] == "missing_byline"
    assert [e["identity_basis"] for e in row["bibliography_evidence"]] == [
        "same_verified_pmid_only",
        "pmid_with_conflicting_or_unparsed_doi",
    ]
    assert row["bibliography_evidence"][0]["matches_med_display"] is None
    missing = audit.work_row("10.1234/ex", records, bib, [])
    assert (missing["med_comparison"], missing["bibliography_comparison"]) == (
        "no_matching_med_article",
        "no_same_record_item",
    )


def test_ordered_full_names_and_initials_are_distinct(audit):
    names = [
        {"firstName": n.split()[0], "lastName": n.split()[1]} for n in audit.BYLINE.split(", ")
    ]
    normalized = ", ".join(f"{n['lastName']} {n['firstName'][0]}" for n in names)
    assert (
        audit.med_agreement({"names": names, "authors": normalized + "."})
        == "full_ordered_name_match"
    )
    assert (
        audit.med_agreement({"names": [], "authors": normalized})
        == "ordered_surnames_initials_match"
    )
    assert audit.native_agreement(normalized.replace("Su Q", "Another Q")) == "different_display"


def test_reverse_match_has_its_own_doi_and_native_reference(audit, tmp_path, monkeypatch):
    names = [
        {"firstName": a.split()[0], "lastName": a.split()[1]} for a in audit.BYLINE.split(", ")
    ]
    first = {
        "source": "MED",
        "id": "1",
        "pmid": "1",
        "doi": "10.1234/original",
        "authorString": "Other A",
        "authorList": {"author": []},
    }
    other = {
        "source": "MED",
        "id": "2",
        "pmid": "2",
        "doi": "10.1234/other",
        "authorString": "Retained display",
        "authorList": {"author": names},
    }
    page = json.dumps(
        {
            "request": {"resultType": "core"},
            "resultList": {"result": [first, other, {**other, "source": "PMC"}]},
        }
    ).encode()
    (tmp_path / "responses").mkdir()
    (tmp_path / "responses/page.json").write_bytes(page)
    manifest = (audit.digest(page) + "  responses/page.json\n").encode()
    (tmp_path / "CORE.sha256").write_bytes(manifest)
    monkeypatch.setattr(audit, "MANIFESTS", [("CORE.sha256", audit.digest(manifest))])
    direct, reverse, extent = audit.med_items(tmp_path, {"10.1234/original"}, False)
    assert list(direct) == ["10.1234/original"]
    assert list(reverse) == ["10.1234/other"]
    assert reverse["10.1234/other"][0]["pointer"] == "/resultList/result/1"
    assert reverse["10.1234/other"][0]["qm_byline_comparison"] == "full_ordered_name_match"
    assert extent["distinct_pairs"] == 2
    raw = {
        "General": {"BacDive-ID": 9},
        "Reference": [{"authors": "Third author", "doi/url": "10.1234/other"}],
    }
    ref, _, _ = audit.native_items([raw], False, set(reverse))
    assert ref["10.1234/other"][0]["authors"] == "Third author"
