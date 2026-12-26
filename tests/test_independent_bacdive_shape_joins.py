"""Guard the independent field-reference audit against overinterpreting an absent DOI link."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import catalog_bacdive_dois_20261209 as catalog
import count_bacdive_shape_field_joins_20261209 as audit
import verify_bacdive_citation_sidecars_20261208 as raw_reader
from count_bacdive_shape_field_joins_20261209 import cohort, shape_values, uncatalogued_owner
from replay_bacdive_shape_pilot_20261209 import pinned, row_at, sha, verified_tsv


def test_pilot_verifies_tail_after_selected_row(tmp_path):
    path = tmp_path / "edges.tsv"
    data = b"subject\tobject\none\ttwo\nthree\tfour\n"
    path.write_bytes(data)
    row, digest = row_at(path, sha(data), 1)
    assert row == {"subject": "one", "object": "two"}
    assert digest == sha(b"one\ttwo\n")
    path.write_bytes(data + b"changed\ttail\n")
    with pytest.raises(ValueError, match="Input changed"):
        row_at(path, sha(data), 1)


def test_producer_columns_and_rows_survive_path_replacement(tmp_path):
    path = tmp_path / "producer.tsv"
    data = (b"object\tsubject\tpredicate\trelation\tprimary_knowledge_source\n"
            b"shape\tkgmicrobe.strain:bacdive_1\tbiolink:has_phenotype\trel\tinfores:bacdive\n")
    path.write_bytes(data)
    with verified_tsv(path, sha(data)) as (header, rows):
        other = tmp_path / "other.tsv"
        other.write_bytes(data.replace(b"shape", b"other"))
        other.replace(path)
        columns = header.rstrip().split(b"\t")
        found = list(cohort(columns, rows, {b"shape"}, columns))
    assert found == [(1, 1, "shape", b"rel", tuple(data.splitlines()[1].split(b"\t")))]
    with pytest.raises(ValueError, match="Input changed"):
        with verified_tsv(path, sha(data)) as (_, rows):
            list(rows)


def test_pinned_manifest_returns_the_verified_bytes(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_bytes(b"{}")
    verified = pinned(path, sha(b"{}"))
    path.write_bytes(b"[]")
    assert verified == b"{}"
    with pytest.raises(ValueError, match="Input changed"):
        pinned(path, sha(b"{}"))


def test_omitted_catalogue_anchor_can_have_one_real_reference():
    ids = {"7": ["/0/Reference/0"], "8": ["/0/Reference/1", "/0/Reference/2"]}
    assert uncatalogued_owner({"@ref": 7}, ids, {}) == (
        {"unique_raw_reference_without_literal_bibliographic_doi"}, set())
    ambiguous = {"8": {("/0/Reference/1", "10.1234/ambiguous")}}
    assert uncatalogued_owner({"@ref": ["008", 9, False]}, ids, ambiguous) == ({
        "raw_ambiguous_reference", "raw_missing_reference", "raw_invalid_reference"
    }, set())
    assert uncatalogued_owner({"@ref": []}, ids, {}) == ({"raw_empty_reference_list"}, set())
    assert uncatalogued_owner({}, ids, {}) == ({"raw_owner_has_no_at_ref"}, set())
    with pytest.raises(ValueError, match="pointers differ"):
        uncatalogued_owner({"@ref": 7}, ids, {"7": {("/0/Reference/1", "10.1234/wrong")}})


def test_leaf_keeps_its_actual_reference_owning_object():
    inner = {"cell shape": "B", "@ref": 22}
    outer = {"cell shape": ["A", inner], "@ref": 11}
    assert list(shape_values(outer["cell shape"], "/owner", "/owner/cell shape", outer)) == [
        ("A", "/owner", outer), ("B", "/owner/cell shape/1", inner)
    ]


@pytest.mark.parametrize(("ref", "reference", "expected_dois"), [
    ("007", {"doi/url": "10.1234/matching"}, 1),
    (7, {"bibliography": {"DOI": "10.1234/matching"}}, 1),
    (7, {"note": "text candidate 10.1234/untyped"}, 0),
    ([8, "007", 7], {"doi/url": "10.1234/matching"}, 2),
])
def test_omitted_shape_link_replays_exact_reference(tmp_path, monkeypatch, ref, reference, expected_dois):
    """Replay a single ordinal and two strains whose omitted links share an ID."""
    data = tmp_path / "data"
    release = data / "merged/20260929"
    producer = data / "transformed/bacdive"
    for folder in (release, producer, data / "raw"):
        folder.mkdir(parents=True)
    edge = (b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\n"
            b"kgmicrobe.strain:bacdive_1\tbiolink:has_phenotype\tterm\tRO:0002200\tinfores:bacdive\n"
            b"kgmicrobe.strain:bacdive_2\tbiolink:has_phenotype\tterm\tRO:0002200\tinfores:bacdive\n")
    for folder, name, manifest, pin in (
        (release, "merged-kg_edges.tsv", "manifest.json", "RELEASE"),
        (producer, "edges.tsv", "source_finalization.json", "FINAL"),
    ):
        (folder / name).write_bytes(edge)
        payload = json.dumps({"members": {name: {"sha256": sha(edge)}}}).encode()
        (folder / manifest).write_bytes(payload)
        monkeypatch.setattr(audit, pin, sha(payload))
    scope = {"release_manifest_sha256": audit.RELEASE, "edge_member_sha256": sha(edge)}
    monkeypatch.setattr(audit, "eligible_ordinals", lambda _: (b"\x03", scope))
    monkeypatch.setattr(audit, "terms_and_aliases", lambda _: ({b"term"}, {"A": "term"}))
    records = [
        {"General": {"BacDive-ID": 1},
         "Morphology": {"cell morphology": {"cell shape": "A", "@ref": ref}},
         "Reference": [{"@id": 7, **reference},
                       {"@id": 8, "doi/url": "10.1234/other"}]},
        {"General": {"BacDive-ID": 2},
         "Morphology": {"cell morphology": {"cell shape": "A", "@ref": 7}},
         "Reference": [{"@id": 7, "doi/url": "10.1234/other-record"}]},
    ]
    raw = json.dumps(records).encode()
    (data / "raw/bacdive_strains.json").write_bytes(raw)
    monkeypatch.setattr(raw_reader, "RAW_SHA", sha(raw))
    monkeypatch.setattr(audit, "RAW", sha(raw))
    path = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(path)) as db:
        catalog.populate(db, enumerate(records), "full", sha(raw))
        deleted = db.execute("DELETE FROM field_reference_links WHERE reference_id='7'").rowcount
        assert deleted == (3 if isinstance(ref, list) else 2)
        db.commit()
    monkeypatch.setattr(audit, "CATALOG", sha(path.read_bytes()))
    result = audit.run(tmp_path, tmp_path, path, 1)
    if expected_dois:
        assert result["dispositions"] == {"shape_field_with_linked_bibliographic_doi": 1}
        assert result["unlinked_source_details"] == {}
    else:
        assert result["dispositions"] == {"shape_field_without_unique_literal_bibliographic_doi": 1}
        assert result["unlinked_source_details"] == {"unique_raw_reference_without_literal_bibliographic_doi": 1}
    assert result["distinct_uniquely_field_linked_bibliographic_dois"] == expected_dois
    assert result["scientific_review_credit"] == 0

    both = audit.run(tmp_path, tmp_path, path, None)
    assert both["eligible"] == 2
    assert both["dispositions"] == (
        {"shape_field_with_linked_bibliographic_doi": 2} if expected_dois else
        {"shape_field_with_linked_bibliographic_doi": 1,
         "shape_field_without_unique_literal_bibliographic_doi": 1}
    )
    assert both["distinct_uniquely_field_linked_bibliographic_dois"] == expected_dois + 1
    assert both["unlinked_source_details"] == result["unlinked_source_details"]
    assert both["scientific_review_credit"] == 0
