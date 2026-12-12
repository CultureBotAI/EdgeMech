"""Check collection citation roles, native DOI spans and archived identifier boundaries."""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_collection_deposit_article_identifiers_20261212 as article  # noqa: E402
import compare_collection_deposit_taxon_citations_20261212 as collection  # noqa: E402
import verify_collection_literal_sources_20261212 as replay  # noqa: E402


def test_physical_replay_binds_unchanged_pilot_to_index():
    row = {"ordinal": 4}
    pins = {"release": "a" * 64, "index": "b" * 64}
    previous = replay.encode({"inputs": pins, "rows": [row]})
    replay.verify_saved_pilot(previous, pins, row)
    with pytest.raises(ValueError, match="inputs or pilot"):
        replay.verify_saved_pilot(previous, {**pins, "index": "c" * 64}, row)


def test_abstract_spans_distinguish_longer_deposits_and_preserve_inline_markup():
    source = (
        "<p>Unit&nbsp;1.20<sup>T</sup>, <i>Unit</i> 1.2<sup>T</sup>.</p>"
        "<p>Unit 1.2-3, Unit 1.2.0, Q-Unit 1.2, Unit 1.2.</p>"
    )
    text = article.normalized_abstract(source)
    hits = article.token_spans(text, "Unit 1.2")
    assert [text[a:b] for a, b in hits] == ["Unit 1.2", "Unit 1.2"]
    assert text[hits[0][1] :].startswith(". Unit 1.2-3")
    assert article.token_spans(text, "UNIT 1.2") == []


def test_numbered_witness_preserves_literal_offsets_and_qualification():
    owner = {
        "index": 1,
        "bacdive_id": 3,
        "possible_doi": ["10.1234/abc"],
        "strict_doi": [],
        "resolution": "complete",
        "matches": [
            {
                "field": "/deposit",
                "token": "ZZ 1",
                "ref_pointer": "/@ref",
                "status": "unique_reference_items",
                "items": [
                    {
                        "id": 5,
                        "candidates": [
                            {
                                "item": "/Reference/0",
                                "typed_doi": [["/Reference/0/doi", "10.1234/abc"]],
                            }
                        ],
                    }
                ],
            }
        ],
    }
    row = {"deposit_citation_owners": [owner], "qualified_single_owner": False}
    item = {
        "normalized_doi": "10.1234/abc",
        "pointer": "/Reference/0/doi",
        "reference_pointer": "/Reference/0",
        "reference_id": 5,
        "raw_token": "10.1234/ABC",
        "start_char": 16,
        "end_char": 27,
        "role": "reference_doi",
    }
    records = {"1": {"bacdive_id": 3, "record_doi_mentions": [item]}}
    (witness,) = collection.deposit_works(row, records)["10.1234/abc"]
    assert witness["qualified"] is False
    assert witness["literal_spans"] == [["10.1234/ABC", 16, 27]]
    owner["strict_doi"] = ["10.1234/abc"]
    with pytest.raises(ValueError, match="Unqualified"):
        collection.deposit_works(row, records)
    row["qualified_single_owner"] = True
    assert collection.deposit_works(row, records)["10.1234/abc"][0]["qualified"] is True
    item["role"] = "bibliography_doi"
    with pytest.raises(ValueError, match="Numbered DOI"):
        collection.deposit_works(row, records)


def test_native_join_uses_literal_column_and_target_membership():
    doi = "10.1234/native"
    native = {
        "line": 1,
        "sha256": "f" * 64,
        "pubmed_id": "0",
        "medline_id": "123",
        "url": "",
        "citation_text": "",
        "native_taxid_list_length": 1,
        "doi_literals": [],
    }
    report = {
        "citations": {"99": native},
        "taxa": {"7": {"citations": [{"cit_id": "99", "taxid_list_index": 0}]}},
    }
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(collection.SCHEMA)
        collection.insert_taxa(db, report)
        for n in (7, 8):
            db.execute(
                "INSERT INTO originals VALUES(?,?,?,?,?,?,NULL,1)",
                (n, str(n), "a" * 64, "strain", str(n), "[]"),
            )
            db.execute("INSERT INTO deposit_fields VALUES(?,?,1,'[]')", (n, doi))
        assert db.execute("SELECT * FROM literal_matches").fetchall() == []
        db.execute("DELETE FROM membership")
        db.execute("DELETE FROM citations")
        native.update(
            url=doi,
            doi_literals=[{"column": "url", "literal": doi, "span": [0, len(doi)], "key": doi}],
        )
        collection.insert_taxa(db, report)
        assert db.execute("SELECT ordinal,doi,source_column FROM literal_matches").fetchall() == [
            (7, doi, "url")
        ]
        db.execute("DELETE FROM citation_dois")
        db.execute("DELETE FROM membership")
        db.execute("DELETE FROM citations")
        native["doi_literals"][0]["span"][0] = 1
        with pytest.raises(ValueError, match="span"):
            collection.insert_taxa(db, report)
