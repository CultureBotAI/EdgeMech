"""Check positive and negative bibliographic controls for the frozen-title audit."""

import csv
import hashlib
import importlib
import json
import zipfile
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("audit_literal_citation_titles_20261213")


def references():
    rows = [
        {"@id": 4, "doi/url": "10.1234/a", "pubmed": 11, "title": "<i>Beta</i>: paper."},
        {"@id": 5, "doi/url": "10.1234/b", "pubmed": 12, "title": "Alpha paper"},
    ]
    record = {"General": {"BacDive-ID": 9}, "Reference": rows}
    positions = [
        dict(
            record_index=3,
            bacdive_id=9,
            pointer=f"/3/Reference/{i}/doi~1url",
            role="reference_doi",
            raw_token=item["doi/url"],
            normalized_doi=item["doi/url"],
            start_char=0,
            end_char=len(item["doi/url"]),
            reference_id=str(item["@id"]),
        )
        for i, item in enumerate(rows)
    ]
    works = {
        "10.1234/a": {("11", "alpha paper"): "a#1"},
        "10.1234/b": {("12", "beta paper"): "b#2"},
    }
    return record, positions, works


def test_pinned_supplemental_med_pages_keep_locations_and_conflicts(audit, tmp_path, monkeypatch):
    def page(pmid, doi, title):
        row = {"source": "MED", "id": pmid, "doi": doi, "title": title}
        return json.dumps({"resultList": {"result": [row]}}).encode()

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    original = tmp_path / "field.zip"
    member = "a" * 64 + ".json"
    with zipfile.ZipFile(original, "w") as z:
        z.writestr("responses/" + member, page("9", "10.1234/a", "One"))
    monkeypatch.setattr(audit, "MED_SHA", digest(original))
    extra = tmp_path / "other.zip"
    with zipfile.ZipFile(extra, "w") as z:
        z.writestr(member, page("10", "10.1234/a", "Two"))
        z.writestr("source.sha256", "inventory")
    plain = tmp_path / "part.response"
    plain.write_bytes(page("11", "10.1234/b", "Three"))
    sources = [(digest(extra), extra), (digest(plain), plain)]
    works = audit.load_med(original, sources)
    assert works["10.1234/a"] == {
        ("9", "one"): f"responses/{member}#0",
        ("10", "two"): f"sha256:{digest(extra)}/{member}#0",
    }
    assert works["10.1234/b"] == {("11", "three"): f"sha256:{digest(plain)}#0"}
    plain.write_bytes(page("12", "10.1234/b", "Changed"))
    with pytest.raises(ValueError, match="digest mismatch"):
        audit.load_med(original, sources)


@pytest.mark.parametrize("duplicate", [False, True])
def test_mixed_or_duplicate_zip_page_names_fail(audit, tmp_path, monkeypatch, duplicate):
    archive = tmp_path / "mixed.zip"
    page = '{"resultList":{"result":[]}}'
    name = "b" * 64 + ".json"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(name, page)
        if duplicate:
            with pytest.warns(UserWarning, match="Duplicate name"):
                z.writestr(name, page)
        else:
            z.writestr("unrecognized.json", page)
    monkeypatch.setattr(audit, "MED_SHA", hashlib.sha256(archive.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="Duplicate response|Unrecognized response"):
        audit.load_med(archive)


def test_both_directions_required(audit):
    record, positions, works = references()
    rows = audit.compare_record(record, positions, works)
    assert [(r["other_title_doi"], r["reciprocal"]) for r in rows] == [
        ("10.1234/b", 1),
        ("10.1234/a", 1),
    ]
    record["Reference"][1]["title"] = "Unrelated paper"
    rows = audit.compare_record(record, positions, works)
    assert rows[0]["other_title_doi"] == "10.1234/b"
    assert not any(r["reciprocal"] for r in rows)


def test_ambiguous_med_and_pmid_disagreement(audit):
    record, positions, works = references()
    record["Reference"][0]["pubmed"] = 99
    rows = audit.compare_record(record, positions, works)
    assert rows[0]["pmid_status"] == "differs"
    assert not any(r["reciprocal"] for r in rows)
    works["10.1234/a"][("99", "another title")] = "a#2"
    rows = audit.compare_record(record, positions, works)
    assert rows[0]["title_status"] == "multiple_med_identities"
    assert rows[1]["other_title_doi"] == ""


def test_singleton_bibliography_and_missing_title(audit):
    record, positions, works = references()
    record["External links"] = {"literature": {"DOI": "10.1234/a", "Pubmed-ID": 11}}
    pos = dict(
        positions[0],
        role="bibliography_doi",
        pointer="/3/External links/literature/DOI",
        reference_id=None,
    )
    rows = audit.compare_record(record, [pos], works)
    assert rows[0]["title_status"] == "title_missing"
    assert rows[0]["pmid_status"] == "matches"
    assert not rows[0]["reciprocal"]


@pytest.mark.parametrize(
    "key,value",
    [
        ("start_char", 1),
        ("bacdive_id", 42),
        ("record_index", 1),
        ("reference_id", "42"),
        ("role", "bibliography_doi"),
        ("pointer", "/3/Reference/-2/doi~1url"),
        ("pointer", "/3/Reference/00/doi~1url"),
    ],
)
def test_mismatched_source_tuple_fails(audit, key, value):
    record, positions, _ = references()
    with pytest.raises(ValueError):
        audit.resolve_item(record, dict(positions[0], **{key: value}))


def test_matching_value_outside_native_role_fails(audit):
    record, positions, _ = references()
    record["Other"] = record["Reference"]
    with pytest.raises(ValueError, match="Citation role mismatch"):
        audit.resolve_item(record, dict(positions[0], pointer="/3/Other/0/doi~1url"))


def test_native_key_roles_count_empty_positions_and_distinct_shared_titles(audit, tmp_path):
    (tmp_path / "positions.tsv").write_text(
        "literal_doi\trole\tnative_title_sha256\n"
        "a\treference_doi\tfirst\na\treference_doi\tfirst\na\tbibliography_doi\tfirst\n"
        "b\treference_doi\t\nb\tbibliography_doi\tsecond\n"
        "c\tbibliography_doi\t\n"
        "d\treference_doi\tthird\nd\tbibliography_doi\tfourth\n"
    )
    assert audit.write_key_roles(tmp_path) == {
        "same_nonempty_title_sets": 1,
        "missing_titles_in_a_role": 1,
        "bibliography_only": 1,
        "disjoint_titles": 1,
    }
    with (tmp_path / "key-roles.tsv").open() as stream:
        rows = list(csv.DictReader(stream, dialect="excel-tab"))
    assert rows[0]["shared_titles"] == "1" and rows[0]["numbered_positions"] == "2"
    assert rows[1]["untitled_positions"] == "1"
