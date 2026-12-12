import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_numbered_reference_byline_20261212")


def test_native_passes_consume_the_authenticated_copy(audit, tmp_path):
    raw = tmp_path / "raw.json"
    raw.write_bytes(b'[{"identity": 1}]')
    pin = audit.digest(raw.read_bytes())
    with audit.verified_native_archive(raw, pin) as snapshot:
        raw.write_bytes(b'[{"identity": 2}]')
        assert list(audit.array_records(snapshot)) == [{"identity": 1}]
        raw.unlink()
        assert list(audit.array_records(snapshot)) == [{"identity": 1}]
    assert not snapshot.exists()
    raw.write_bytes(b"[]")
    with (
        pytest.raises(ValueError, match="Native release differs"),
        audit.verified_native_archive(raw, pin),
    ):
        pytest.fail("An unauthenticated snapshot was released")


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
    assert audit.med_agreement({"names": names, "authors": None}) == "full_ordered_name_match"
    unmatched = [{"firstName": "Other", "lastName": "Author"}]
    assert (
        audit.med_agreement({"names": unmatched, "authors": None}) == "different_structured_names"
    )
    for structured, authors in [(unmatched, audit.BYLINE), (names, "Other A")]:
        assert (
            audit.med_agreement({"names": structured, "authors": authors})
            == "conflicting_structured_and_displayed_byline"
        )
    only_initials = [{"lastName": n["lastName"], "initials": n["firstName"][0]} for n in names]
    assert (
        audit.med_agreement({"names": only_initials, "authors": None})
        == "ordered_surnames_initials_match"
    )


def test_each_structured_person_contributes_at_the_available_precision(audit):
    names = [
        {"firstName": a.split()[0], "lastName": a.split()[1]} for a in audit.BYLINE.split(", ")
    ]
    names[-1] = {"lastName": "Zheng", "initials": "H"}
    assert (
        audit.med_agreement({"authors": None, "names": names}) == "ordered_surnames_initials_match"
    )
    assert (
        audit.med_agreement({"authors": audit.BYLINE, "names": names}) == "full_ordered_name_match"
    )
    names[-1] = {"lastName": "Zheng"}
    assert audit.med_agreement({"authors": None, "names": names}) == "incomplete_structured_names"
    names[0]["lastName"] = "Other"
    for last in ({"lastName": "Zheng"}, {"lastName": "Zheng", "initials": "H"}):
        names[-1] = last
        assert (
            audit.med_agreement({"authors": None, "names": names}) == "different_structured_names"
        )
        assert (
            audit.med_agreement({"authors": audit.BYLINE, "names": names})
            == "conflicting_structured_and_displayed_byline"
        )


def test_agreement_is_restricted_to_compatible_identifiers(audit):
    articles = [
        {"pmid": "3", "names": [], "authors": audit.BYLINE},
        {"pmid": "8", "names": [], "authors": "Other A"},
    ]
    bib = {
        "/2": [{"doi_raw": "10.1234/x", "pmid_raw": p, "authors": audit.BYLINE} for p in (999, 8)]
    }
    row = audit.work_row("10.1234/x", [{"record": "/2"}], bib, articles)
    rejected, admitted = row["bibliography_evidence"]
    assert (rejected["identity_basis"], rejected["matches_med_display"]) == (
        "doi_with_conflicting_pmid",
        None,
    )
    assert (admitted["identity_basis"], admitted["matches_med_display"]) == ("same_doi", False)
    assert row["bibliography_items"] == 1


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
        "authorString": ", ".join(n["lastName"] + " " + n["firstName"][0] for n in names),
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


def test_reverse_canary_requires_all_three_owners(audit):
    article = {
        "page_sha256": audit.QM_RESPONSE,
        "pointer": "/resultList/result/52",
        "pmid": "31560340",
        "doi_raw": audit.REVERSE_DOI,
        "qm_byline_comparison": "full_ordered_name_match",
    }
    ref = {"pointer": "/91554/Reference/3", "number": 69503, "doi_raw": audit.REVERSE_DOI}
    bib = {
        "pointer": "/91554/External links/literature/0",
        "doi_raw": audit.REVERSE_DOI,
        "pmid_raw": "31560340",
        "identity_basis": "same_doi",
        "matches_med_display": True,
    }
    work = {
        "med_doi": audit.REVERSE_DOI,
        "retained_med_evidence": [article],
        "native_numbered_items": [ref],
        "same_record_bibliography": [bib],
    }
    audit.check_reverse_pilot([work])
    with pytest.raises(ValueError, match="Reverse pilot work differs"):
        audit.check_reverse_pilot([])
    for field in ("retained_med_evidence", "native_numbered_items", "same_record_bibliography"):
        with pytest.raises(ValueError, match="Reverse pilot evidence differs"):
            audit.check_reverse_pilot(
                [{**work, field: [{**work[field][0], "pointer": "/elsewhere"}]}]
            )
