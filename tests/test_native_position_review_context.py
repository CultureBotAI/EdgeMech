"""Source-role and physical deduplication tests for the 1,115 citation-position index."""

import csv
import gzip
import hashlib
import importlib
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    reader = importlib.import_module("build_native_position_review_context")
    inputs = {}
    aliases = tmp_path / "aliases.tsv"
    aliases.write_text("literal_key\tacquisition_work\na\tindexed-a\nb\tindexed-a\n")
    inputs["aliases"] = (aliases.name, hashlib.sha256(aliases.read_bytes()).hexdigest())

    def table(name, fields, rows):
        path = tmp_path / f"{name}.gz"
        with gzip.open(path, "wt", newline="") as dst:
            writer = csv.writer(dst, delimiter="\t")
            writer.writerow(fields.split())
            writer.writerows(rows)
        inputs[name] = (path.name, hashlib.sha256(path.read_bytes()).hexdigest())

    table("registered", "doi", [("a",)])
    table("inclusive", "doi", [("a",), ("b",)])
    table(
        "positions",
        "raw_index bacdive_id series pointer start_char end_char source_role doi raw_doi_spelling pmid",
        [
            (0, 10, "literal", "/0/Reference/0/doi", 0, 1, "reference_doi", "a", "A", ""),
            (
                0,
                10,
                "literal",
                "/0/External links/literature/doi",
                5,
                6,
                "bibliography_doi",
                "a",
                "a",
                "",
            ),
            (
                1,
                11,
                "pmid_item",
                "/1/External links/literature/0",
                "",
                "",
                "bibliography",
                "",
                "",
                "123",
            ),
        ],
    )
    table(
        "items",
        "item_pointer pmid native_role v11_bacdive_id record_pointer publisher_inclusive_effective_doi publisher_attribution_role",
        [
            (
                "/1/External links/literature/0",
                "123",
                "bibliography",
                11,
                "/1",
                "b",
                "publisher_declared",
            )
        ],
    )
    table("record_keys", "bacdive_id doi", [(10, "a"), (11, "b")])
    table(
        "standard",
        "doi " + " ".join((*reader.CONTEXT, *reader.STRICT)),
        [("a", 1, 1, 0, 1, 1, 0), ("b", 1, 1, 0, 0, 0, 0)],
    )
    census = tmp_path / "census.sqlite"
    with sqlite3.connect(census) as db:
        db.executescript("""
            CREATE TABLE ph(o,occ,h,role,pred,src);
            CREATE TABLE pub(o,occ,h,role);
            CREATE TABLE reg(o,occ,h,role);
            CREATE TABLE dc(o,occ,h,doi,work,fam,cl,flag);
            CREATE TABLE case_record(o,occ,pred,rec);
            INSERT INTO ph VALUES(1,'occ','sha','authored','predicate','source'),
                                 (2,'other','row','historical','biolink:subclass_of','source');
            INSERT INTO pub VALUES(1,'occ','sha','authored');
            INSERT INTO case_record VALUES(1,'occ','predicate',10),(1,'occ','predicate',11),
                                          (2,'other','biolink:subclass_of',10);
            INSERT INTO dc VALUES(1,'occ','sha','a','indexed-a','family','sole',1);
        """)
    db.close()
    inputs["census"] = (census.name, hashlib.sha256(census.read_bytes()).hexdigest())
    monkeypatch.setattr(reader, "INPUTS", inputs)
    return reader, table


def test_context_positions_and_review_are_independently_counted(sample, tmp_path):
    reader, _ = sample
    dest = tmp_path / "result.sqlite"
    reader.build(tmp_path, dest)
    with sqlite3.connect(dest) as db:
        assert db.execute("SELECT * FROM work_coverage ORDER BY doi").fetchall() == [
            ("a", 1, 1, 0, 1, 1, 0),
            ("b", 1, 1, 0, 0, 0, 0),
        ]
        assert (
            db.execute("""SELECT doi,citing_positions,numbered_reference,external_bibliography,
            has_inclusive_only_assignment FROM original_work_context ORDER BY doi""").fetchall()
            == [("a", 2, 1, 1, 0), ("b", 1, 0, 1, 1)]
        )
        assert db.execute("SELECT doi,indexed_work,strict FROM direct_decisions").fetchone() == (
            "a",
            "indexed-a",
            1,
        )
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (1,)
        assert (
            db.execute("""SELECT doi,mixed_both_lists,mixed_with_inclusive_only_position,
            mixed_strict_with_record_context FROM work_position_coverage ORDER BY doi""").fetchall()
            == [("a", 1, 0, 1), ("b", 0, 1, 0)]
        )
    db.close()


def test_attachment_explicitly_enables_uri_handling(sample, tmp_path, monkeypatch):
    reader, _ = sample
    folder = tmp_path / "case #1 ? 100%"
    folder.mkdir()
    dest = folder / "index.sqlite"
    connect = sqlite3.connect

    def require_uri(path, **kwargs):
        # Some SQLite builds interpret URI filenames even without the explicit flag.
        assert kwargs.get("uri") is True
        return connect(path, **kwargs)

    monkeypatch.setattr(reader.sqlite3, "connect", require_uri)
    reader.build(tmp_path, dest)
    with connect(dest.resolve().as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (1,)
    db.close()


def test_missing_record_link_fails_before_publishing(sample, tmp_path):
    reader, table = sample
    table("record_keys", "bacdive_id doi", [(10, "a")])
    dest = tmp_path / "broken.sqlite"
    with pytest.raises(ValueError, match="record/work links"):
        reader.build(tmp_path, dest)
    assert not dest.exists()


def test_indexed_article_deduplicates_originals_across_literal_keys(sample, tmp_path):
    reader, _ = sample
    dest = tmp_path / "article.sqlite"
    reader.build(tmp_path, dest, indexed_work="indexed-a")
    with sqlite3.connect(dest) as db:
        assert db.execute("SELECT count(*) FROM original_work_context").fetchone() == (2,)
        assert db.execute("""SELECT indexed_work,literal_keys,citing_positions,citing_records,
            numbered_reference,external_bibliography,has_inclusive_only_assignment
            FROM original_indexed_work_context""").fetchall() == [("indexed-a", 2, 3, 2, 1, 1, 1)]
        assert db.execute("""SELECT mixed_context,public_m5_context,registered_m5_context,
            mixed_position_originals,mixed_both_lists FROM indexed_work_coverage""").fetchone() == (
            1,
            1,
            0,
            3,
            1,
        )
    db.close()
