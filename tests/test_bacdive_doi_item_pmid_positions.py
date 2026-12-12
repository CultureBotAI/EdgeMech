"""Test exact bibliographic item ownership in the native DOI position audit, #321."""

import csv
import gzip
import hashlib
import io
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import export_bacdive_doi_item_pmids_20261212 as exporter
from bacdive_same_item_pmids_20261209 import item_sources
from catalog_bacdive_dois_20261209 import doi_literals
from export_bacdive_doi_item_pmids_20261212 import Position, key_summary, project, table


@pytest.mark.parametrize(
    "fault", ["missing_sibling", "changed_sibling", "missing_manifest", "replaced_manifest"]
)
def test_unfinished_or_changed_pilot_fails_before_population_inputs(tmp_path, monkeypatch, fault):
    directory = tmp_path / "pilot"
    directory.mkdir()
    members = {
        "positions.tsv.gz": gzip.compress(b"header\n"),
        "keys.tsv.gz": b"keys",
        "summary.json": b"{}",
        "conflicts.tsv": b"header\n",
    }
    manifest = "".join(
        f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in sorted(members.items())
    ).encode()
    monkeypatch.setattr(exporter, "PILOT_MANIFEST", hashlib.sha256(manifest).hexdigest())
    for name, raw in members.items():
        (directory / name).write_bytes(raw)
    seal = directory / "SHA256SUMS"
    seal.write_bytes(manifest)
    assert exporter.verified_pilot(directory) == b"header\n"
    if fault == "missing_sibling":
        (directory / "summary.json").unlink()
    elif fault == "changed_sibling":
        (directory / "summary.json").write_bytes(b"changed")
    elif fault == "missing_manifest":
        seal.unlink()
    else:
        seal.write_bytes(manifest.replace(b"summary.json", b"another.json"))
    expected = "SHA256SUMS" if "manifest" in fault else "summary.json"
    with pytest.raises((ValueError, FileNotFoundError), match=expected):
        exporter.run(tmp_path / "missing-root", tmp_path / "missing-raw", tmp_path, "full")


def example_rows(record):
    result = []
    for (role, ptr), source in item_sources(record, 12, Counter()).items():
        obj, field, *_ = source
        for token, start, end, key in doi_literals(obj[field]):
            ref = ptr.rsplit("/", 1)[0] if role == "reference_doi" else None
            normalized = str(int(obj["@id"])) if "@id" in obj else None
            citation = role, ptr, key, token, start, end, ref, normalized
            result.append(project(12, 16, source, citation))
    return result


KEY = "10.1000/abc"


def test_unpaired_pointer_is_retained_when_other_role_has_pmid_for_same_doi():
    rows = example_rows(
        {
            "Reference": {"doi/url": KEY, "@id": "00008"},
            "External links": {"literature": {"DOI": KEY, "Pubmed-ID": 99}},
        }
    )
    ref, bibliography = rows
    assert (ref.pair_status, ref.valid_pmids_json, ref.pmid_fields_json) == (
        "missing_pmid",
        "[]",
        "{}",
    )
    assert (ref.reference_id, ref.raw_reference_id_json, ref.doi_pointer) == (
        "8",
        '"00008"',
        "/12/Reference/doi~1url",
    )
    assert bibliography.item_pointer == "/12/External links/literature"
    assert bibliography.pmid_fields_json == '{"Pubmed-ID":99}'
    assert bibliography.valid_pmids_json == '["99"]'
    assert bibliography.reference_id == bibliography.raw_reference_id_json == ""
    prior = {
        "doi_keys": {
            KEY: {
                "resource_type_from_scheme": "unclassified",
                "mentions": {"reference_doi": 1, "bibliography_doi": 1},
                "same_item_pmids": {"99": {"bibliography_doi": {}}},
            }
        }
    }
    _, summaries, pairs = key_summary(groupby(rows, key=lambda row: row.doi), prior)
    assert summaries == [[KEY, "unclassified", 1, 1, 0, "[]", 1, 1, 1, '["99"]']]
    assert pairs == {KEY: {"99"}}
    wrong = dict(prior["doi_keys"][KEY], same_item_pmids={"99": {"reference_doi": {}}})
    with pytest.raises(ValueError, match="Role-specific"):
        key_summary(groupby(rows, key=lambda row: row.doi), {"doi_keys": {KEY: wrong}})


@pytest.mark.parametrize(
    "fields,status,raw,valid",
    [
        ({"pubmed": None}, "invalid_pmid", '{"pubmed":null}', "[]"),
        ({"pubmed": False}, "invalid_pmid", '{"pubmed":false}', "[]"),
        ({"pubmed": " — "}, "invalid_pmid", '{"pubmed":" — "}', "[]"),
        (
            {"Pubmed-ID": "00099", "pubmed": None},
            "paired_with_invalid",
            '{"Pubmed-ID":"00099","pubmed":null}',
            '["99"]',
        ),
    ],
)
def test_preserve_types_placeholders_and_valid_values(fields, status, raw, valid):
    (row,) = example_rows({"Reference": [{"doi/url": KEY, **fields}]})
    assert (row.pair_status, row.pmid_fields_json, row.valid_pmids_json) == (status, raw, valid)


def test_plural_doi_values_withhold_pmid_and_repeat_spans_are_distinct():
    first, second = example_rows({"Reference": {"doi/url": KEY + " 10.1000/xyz", "pubmed": 99}})
    assert first.pair_status == second.pair_status == "withheld_multiple_dois"
    assert first.valid_pmids_json == second.valid_pmids_json == '["99"]'
    rows = example_rows({"Reference": {"doi/url": KEY + " " + KEY, "pubmed": 99}})
    assert [row.start_char for row in rows] == [0, len(KEY) + 1]
    assert {row.pair_status for row in rows} == {"paired"}
    actual = list(
        csv.DictReader(io.StringIO(table(Position._fields, rows).decode()), delimiter="\t")
    )
    assert [row["item_pointer"] for row in actual] == ["/12/Reference"] * 2
    assert [row["valid_pmids_json"] for row in actual] == ['["99"]'] * 2
