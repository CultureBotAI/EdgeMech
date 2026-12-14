"""Synthetic controls for the retained publisher-position comparison."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

MODULE = runpy.run_path(
    str(Path(__file__).parents[1] / "scripts/adhoc/reconcile_publisher_archive_positions.py")
)


def saved(path, value):
    data = json.dumps(value).encode()
    digest = hashlib.sha256(data).hexdigest()
    target = path(digest)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return digest


def archive(tmp_path, body):
    obj = saved(lambda d: tmp_path / "objects" / "sha256" / d[:2] / d, body)
    meta = {
        "kind": "artifact",
        "media_type": "application/json",
        "object_sha256": obj,
        "identifiers": ["source:publisher:sample"],
    }
    return saved(lambda d: tmp_path / "records" / f"{d}.json", meta), obj


def test_distinct_article_and_repository_fields(tmp_path):
    body = {
        "article": {"pmid": "123", "article_id": "item-4"},
        "journal_edition_doi": {"value": None},
        "repository_identifier": {"doi": "10.9999/deposit"},
    }
    record, obj = archive(tmp_path, body)
    selection = {
        "pmid": "123",
        "record_sha256": record,
        "pmid_pointer": "/article/pmid",
        "locator_pointers": "/article/article_id",
        "article_doi_pointer": "/journal_edition_doi/value",
        "separate_doi_pointer": "/repository_identifier/doi",
    }
    result = MODULE["publisher_records"](tmp_path, [selection])
    assert result["123"][-3:] == ("item-4", "", "10.9999/deposit")
    with pytest.raises(ValueError, match="PMID disagrees"):
        MODULE["publisher_records"](tmp_path, [dict(selection, pmid="124")])
    (tmp_path / "objects" / "sha256" / obj[:2] / obj).write_bytes(b"{}")
    with pytest.raises(ValueError, match="SHA-256"):
        MODULE["publisher_records"](tmp_path, [selection])


def test_repeated_pmid_can_have_separate_native_items():
    items = [{"pmid": "123", "pointer": "one"}, {"pmid": "123", "pointer": "two"}]
    assert list(MODULE["unique"](items, "pointer")) == ["one", "two"]
    with pytest.raises(ValueError, match="duplicate"):
        MODULE["unique"](items + items[:1], "pointer")


@pytest.mark.parametrize("changed", ["locator_pointers", "article_doi_pointer"])
def test_cross_article_fields_are_rejected(tmp_path, changed):
    works = [
        {"pmid": "123", "issue": 4, "doi": None},
        {"pmid": "124", "issue": 5, "doi": None},
    ]
    record, _ = archive(tmp_path, {"works": works})
    selection = {
        "pmid": "123",
        "record_sha256": record,
        "pmid_pointer": "/works/0/pmid",
        "locator_pointers": "/works/0/issue",
        "article_doi_pointer": "/works/0/doi",
        "separate_doi_pointer": "",
    }
    assert MODULE["publisher_records"](tmp_path, [selection])["123"][-3:] == ("4", "", "")
    selection[changed] = selection[changed].replace("/0/", "/1/")
    with pytest.raises(ValueError, match="different article"):
        MODULE["publisher_records"](tmp_path, [selection])


@pytest.mark.parametrize("name", ["previous", "selections"])
def test_removed_rows_fail_trusted_input_pin(tmp_path, name):
    path = tmp_path / f"{name}.tsv"
    path.write_bytes(b"pmid\n123\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert list(MODULE["checked_rows"](path, digest)) == [{"pmid": "123"}]
    path.write_bytes(b"pmid\n")
    with pytest.raises(ValueError, match="SHA-256"):
        MODULE["checked_rows"](path, digest)


def test_failed_output_retries_without_overwriting(tmp_path):
    out = tmp_path / "table.tsv"
    with pytest.raises(OSError, match="write interrupted"):
        with MODULE["staged_tsv"](out) as handle:
            handle.write("incomplete")
            raise OSError("write interrupted")
    assert not list(tmp_path.iterdir())
    with MODULE["staged_tsv"](out) as handle:
        handle.write("complete")
    with pytest.raises(FileExistsError):
        with MODULE["staged_tsv"](out) as handle:
            handle.write("another result")
    assert out.read_text() == "complete"
