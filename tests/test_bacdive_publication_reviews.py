"""Guard the DOI spelling, case identity and source-role boundaries of the publication join."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("join_bacdive_publication_reviews_20261214")


def test_aliases_and_compiler_only_article(reader):
    publications = [
        {"publication_work": "publisher", "standard_indexed_members": "indexed"},
        {"publication_work": "dataset-only", "standard_indexed_members": ""},
    ]
    native = [{"work": "indexed", "literal_keys": "2", "literal_dois": "one|two"}]
    standards, keys, members = reader.publication_keys(publications, native)
    assert standards == {"indexed": "publisher"}
    assert members == {"publisher": ["one", "two"], "dataset-only": []}
    raw = [{"literal_doi": "one", "reads": "1"}, {"literal_doi": "two", "reads": "0"}]
    assert list(reader.field_rows(raw, keys, "dataset-only")) == []
    assert list(reader.field_rows(raw, keys, "publisher")) == [
        {"publication_work": "publisher", **row} for row in raw
    ]
    with pytest.raises(ValueError, match="key sets differ"):
        list(reader.field_rows(raw[:1], keys, None))


def test_two_spellings_one_reviewed_original(reader):
    base = {
        "ordinal": "1",
        "occurrence": "occ",
        "release_sha256": "digest",
        "status_byte": "15",
        "strict_table_status": "strict",
        "indexed_work": "w",
        "body_reading": "UNKNOWN",
        "abstract_reading": "CONFIRMED_COMPLETE",
    }
    decisions = [
        dict(base, literal_doi="d"),
        dict(
            base,
            literal_doi="alias",
            abstract_reading="UNKNOWN",
            body_reading="CONFIRMED_SELECTED_TEXT",
        ),
    ]
    census = {1: ("occ", "digest")}
    result = reader.load_decisions(
        decisions, bytes([15]), census, {"w": "w"}, {"d": "w", "alias": "w"}
    )
    assert result == {(1, "occ", "digest", "w"): {"status": 15, "abstract": True, "body": True}}
    with pytest.raises(ValueError, match="census identity"):
        reader.load_decisions(
            decisions, bytes([15]), {1: ("other", "digest")}, {"w": "w"}, {"d": "w"}
        )


def test_pair_on_documented_original_without_a_strict_decision(reader):
    row = {
        "ordinal": "1",
        "occurrence": "occ",
        "release_sha256": "digest",
        "status_byte": "7",
        "strict_table_status": "outside_strict_table",
        "literal_doi": "d",
        "indexed_work": "w",
    }
    assert (
        reader.load_decisions([row], bytes([7]), {1: ("occ", "digest")}, {"w": "w"}, {"d": "w"})
        == {}
    )


def test_status_distinguishes_subclass_and_unreviewed_record(reader):
    assert reader.status_for(bytes([3]), {}, (1, "occ", "h")) == 3
    with pytest.raises(ValueError, match="outside the eligible"):
        reader.status_for(bytes([1]), {}, (1, "occ", "h"))
    with pytest.raises(ValueError, match="census identity"):
        reader.status_for(bytes([3]), {1: ("occ", "h")}, (1, "occ", "h"))


@pytest.mark.parametrize("status", [67, 11, 39, 151, 215])
def test_status_requires_nested_documented_and_authored_membership(reader, status):
    census = {1: ("occ", "h")} if status & 4 else {}
    with pytest.raises(ValueError, match="membership bits"):
        reader.status_for(bytes([status]), census, (1, "occ", "h"))


@pytest.fixture
def pair_inputs(tmp_path):
    tables = {
        "work_map": "publication_work\tstandard_indexed_members\nw\tw\n",
        "native_works": "work\tliteral_keys\tliteral_dois\nw\t1\td\n",
        "source_pairs": (
            "ordinal\toccurrence_id\trow_sha256\twork\tdataset_citation"
            "\tindependently_identified\tcandidate_only\n1\to\th\tw\t1\t0\t0\n"
        ),
        "field_reading": "literal_doi\tr\nd\t0\n",
        "work_reach": (
            "work\tfigshare_cited\tfigshare_identified\tfigshare_both_roles\tfigshare_candidate_only"
            "\nw\t1\t0\t0\t0\n"
        ),
        "census": "",
        "decisions": "ordinal\n",
    }
    paths = {}
    for role, content in tables.items():
        paths[role] = tmp_path / (role + ".tsv")
        paths[role].write_text(content)
    paths["status"] = tmp_path / "bitmap"
    paths["status"].write_bytes(bytes([3]))
    return paths


def test_pairs_reject_conflicting_off_census_identity(reader, pair_inputs):
    with pair_inputs["source_pairs"].open("a") as stream:
        stream.write("1\tdifferent\th\tw\t1\t0\t0\n")
    with pytest.raises(ValueError, match="Different Figshare occurrence"):
        list(reader.run(pair_inputs, "pairs", None))


def test_pairs_verify_work_reach_even_when_filtered(reader, pair_inputs, capsys):
    path = pair_inputs["work_reach"]
    path.write_text(path.read_text().replace("w\t1\t", "w\t2\t"))
    with pytest.raises(ValueError, match="Different Figshare total"):
        reader.emit(
            reader.run(pair_inputs, "pairs", "w"), reader.output_columns(pair_inputs, "pairs")
        )
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("mode", ["literal", "pairs"])
def test_compiler_only_work_retains_empty_tsv_header(reader, pair_inputs, capsys, mode):
    with pair_inputs["work_map"].open("a") as stream:
        stream.write("compiler\t\n")
    with pair_inputs["work_reach"].open("a") as stream:
        stream.write("compiler\t0\t0\t0\t0\n")
    columns = reader.output_columns(pair_inputs, mode)
    reader.emit(reader.run(pair_inputs, mode, "compiler"), columns)
    assert capsys.readouterr().out == "\t".join(columns) + "\n"
