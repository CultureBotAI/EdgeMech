"""Test citation-child ownership and local source verification for the 2026-12-12 M1 comparison."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import compare_resident_xml_bibliography_delta_20261212 as reader  # noqa: E402
from compare_resident_xml_bibliography_delta_20261212 import inspect  # noqa: E402


@pytest.fixture
def library(tmp_path):
    raw = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
    <front><article-id pub-id-type="doi">10.1000/host</article-id></front>
    <back><ref-list><ref id="x">
    <mixed-citation><pub-id pub-id-type="pmid">52</pub-id></mixed-citation>
    <element-citation><article-title>Example <italic>one</italic></article-title>
      <year>2021</year><volume>B</volume><fpage>12</fpage>
      <ext-link xlink:href="https://doi.org/10.1000/CITED">publisher</ext-link>
      <uri>https://pmc.ncbi.nlm.nih.gov/articles/PMC44/</uri>
      <pub-id pub-id-type="pmid">45</pub-id>
    </element-citation>
    </ref><ref id="y"><mixed-citation>
      <pub-id pub-id-type="pmc">PMC55</pub-id>
      <pub-id pub-id-type="doi">missing DOI</pub-id>
      <article-title>Example one</article-title>
    </mixed-citation></ref></ref-list></back></article>"""
    obj = hashlib.sha256(raw).hexdigest()
    path = tmp_path / "objects/sha256" / obj[:2] / obj
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    record = {"size_bytes": len(raw), "identifiers": ["doi:10.1000/host"], "object_sha256": obj}
    canonical = json.dumps(record).encode()
    key = hashlib.sha256(canonical).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (key + ".json")).write_bytes(canonical)
    return tmp_path, obj, {key: record}


def test_identifiers_match_only_on_their_own_citation_child(library):
    targets = {
        "45": ({"example one"}, ("2021", "b", "12"), set(), set(), ["/45"]),
        "52": (set(), None, set(), set(), ["/52"]),
        "56": (set(), None, set(), set(), ["/56"]),
    }
    result = inspect(*library, targets, {"45": "PMC44", "56": "PMC55"})
    assert result["counts"]["citation_children"] == 3
    assert result["counts"]["doi"] == 1
    first, positive, last = result["matches"]
    assert (first["pmid"], first["ref_id"], first["child"], first["cited_dois"]) == (
        "52",
        "x",
        0,
        [],
    )
    assert (positive["pmid"], positive["ref_id"], positive["child"]) == ("45", "x", 1)
    assert positive["native_items"] == ["/45"]
    assert positive["reasons"] == ["cited_pmid", "cited_pmcid", "exact_title", "coordinates"]
    assert positive["cited_dois"] == ["10.1000/cited"]
    assert (last["pmid"], last["ref_id"], last["reasons"], last["cited_dois"]) == (
        "56",
        "y",
        ["cited_pmcid"],
        [],
    )


def test_raw_source_hash_is_checked_before_comparison(library):
    root, obj, records = library
    (root / "objects/sha256" / obj[:2] / obj).write_bytes(b"<article/>")
    with pytest.raises(ValueError):
        inspect(root, obj, records, {}, {})


def test_changed_json_number_type_fails_catalogue_continuity(tmp_path, monkeypatch):
    old = {str(i): {"size_bytes": 1} for i in range(703)}
    new = {str(i): {"size_bytes": 1} for i in range(847)}
    new["0"]["size_bytes"] = 1.0
    monkeypatch.setattr(reader, "read_json", lambda _, pin: {reader.OLD: old, reader.NEW: new}[pin])
    with pytest.raises(ValueError, match="Catalogue continuity"):
        reader.delta(tmp_path)


@pytest.mark.parametrize("rebind", [False, True])
def test_float_size_rejected_even_in_an_independently_hashed_record(library, rebind):
    root, obj, records = library
    key, record = next(iter(records.items()))
    projected = dict(record, size_bytes=float(record["size_bytes"]))
    if rebind:
        raw = json.dumps(projected).encode()
        key = hashlib.sha256(raw).hexdigest()
        (root / "records" / (key + ".json")).write_bytes(raw)
    with pytest.raises(ValueError, match="Canonical record or object size"):
        inspect(root, obj, {key: projected}, {}, {})
