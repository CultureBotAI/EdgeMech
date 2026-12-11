"""Keep work identity, unconfirmed provider IDs and old table scopes separate."""

import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from append_corroborated_openalex_dois_20261211 import (  # noqa: E402
    PREVIOUS_HEADER,
    control_receipt,
    disposition,
    portable_row,
    read_registry,
)

KEY = "10.1234/test"
REVIEW = dict(pmid="5", openalex_doi=KEY, disposition="primary_article_verified", v4_role="primary_article",
              evidence_source="Crossref", evidence_sha256="b" * 64, reason="Independent bibliographic comparison")
ITEMS = {"5": [dict(openalex_candidate_doi=KEY, native_role="bibliography", item_pointer="/3/b/1")]}
REGISTRY = {KEY: dict(doi=KEY, type="journal-article", page_hashes={"b" * 64})}
CANDIDATE = dict(pmid="5", openalex_doi=KEY)


def test_corroborated_work_and_original_literal_counts():
    assert disposition(CANDIDATE, REVIEW, REGISTRY) == "primary_article"
    row = portable_row(KEY, None, ["5"], ITEMS, set())
    assert row[2:6] == ["0"] * 4 and row[10:16] == ["0"] * 3 + ["NA"] * 3
    assert row[-2:] == ["0", "1"]
    known = list(row[:len(PREVIOUS_HEADER)])
    known[18] = "literal"
    enriched = portable_row(KEY, known, ["5"], ITEMS, set())
    assert enriched[:len(PREVIOUS_HEADER)] == known
    assert enriched[-4] == "literal+registry_corroborated_openalex_pmid"


def test_catalogue_pmid_hit_without_verified_bytes():
    row = portable_row(KEY, None, ["5"], ITEMS, {"pmid:5"})
    assert row[10:16] == ["NA"] * 6


@pytest.mark.parametrize("field,value", [
    ("disposition", "alternate_version_or_deposit"), ("pmid", "8"),
    ("openalex_doi", "10.1234/deposit"), ("evidence_sha256", "a" * 64),
])
def test_primary_row_requires_own_pmid_doi_registry_and_disposition(field, value):
    with pytest.raises(ValueError):
        disposition(CANDIDATE, {**REVIEW, field: value}, REGISTRY)


def test_repository_and_other_unresolved_work_stay_separate():
    alternate = {**REVIEW, "disposition": "alternate_version_or_deposit", "v4_role": "alternate_version"}
    assert disposition(CANDIDATE, alternate, {}) == "alternate_version"
    with pytest.raises(ValueError):
        disposition(CANDIDATE, REVIEW, {KEY: {**REGISTRY[KEY], "type": "posted-content"}})


def test_registry_result_is_the_same_archived_object(tmp_path):
    record = dict(DOI=KEY, type="journal-article")
    raw = json.dumps({"message": {"items": [record]}}).encode()
    raw_sha = hashlib.sha256(raw).hexdigest()
    archive_path = tmp_path / "raw.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("responses/" + raw_sha + ".json", raw)
    source_path = tmp_path / "source.json"
    item = dict(state="crossref_registered", page=0, result_index=0, record=record)
    page = dict(requested=[KEY], sha256=raw_sha)
    archive_sha = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    for case, index in [("good", 0), ("noninteger", False), ("missing", 1)]:
        source_path.write_text(json.dumps({"pages": [page], "by_doi": {KEY: {**item, "result_index": index}}}))
        source_sha = hashlib.sha256(source_path.read_bytes()).hexdigest()
        bundle = [(source_path, source_sha, archive_path, archive_sha)]
        if case == "good":
            assert read_registry(bundle, {KEY})[KEY]["page_hashes"] == {raw_sha}
        else:
            with pytest.raises(ValueError):
                read_registry(bundle, {KEY})


def test_pilot_receipt_identifies_exact_review_and_ordered_sources():
    first, second = ("p", "a" * 64, "z", "b" * 64), ("p2", "c" * 64, "z2", "d" * 64)
    expected = control_receipt("5", b"same row", "e" * 64, [first, second])
    assert expected != control_receipt("5", b"same row", "e" * 64, [second, first])
    assert expected != control_receipt("5", b"same row", "f" * 64, [first, second])
    assert expected != control_receipt("6", b"same row", "e" * 64, [first, second])


def test_same_registered_work_in_two_distinct_response_pages(tmp_path):
    bundle, response_hashes = [], set()
    for i in range(2):
        record = {"DOI": KEY, "type": "journal-article"}
        neighbors = [{"DOI": f"10.1234/other{i}", "type": "journal-article"}]
        raw = json.dumps({"message": {"items": [*neighbors, record]}}).encode()
        page_hash = hashlib.sha256(raw).hexdigest()
        response_hashes.add(page_hash)
        archive_path = tmp_path / f"raw{i}.zip"
        with ZipFile(archive_path, "w") as archive:
            archive.writestr("responses/" + page_hash + ".json", raw)
        source_path = tmp_path / f"source{i}.json"
        page = {"requested": [neighbors[0]["DOI"], KEY], "sha256": page_hash}
        item = {"state": "crossref_registered", "result_index": 1, "record": record, "page": 0}
        source_path.write_text(json.dumps({"pages": [page], "by_doi": {KEY: item}}))
        bundle.append((source_path, hashlib.sha256(source_path.read_bytes()).hexdigest(),
                       archive_path, hashlib.sha256(archive_path.read_bytes()).hexdigest()))
    registry = read_registry(bundle, {KEY})
    assert registry[KEY]["page_hashes"] == response_hashes
    for source_hash in response_hashes:
        assert disposition(CANDIDATE, {**REVIEW, "evidence_sha256": source_hash}, registry) == "primary_article"
