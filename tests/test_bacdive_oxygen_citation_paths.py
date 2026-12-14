"""Check that literal phenotype witnesses retain the citation of their own field."""

import hashlib
import importlib
import json
import sqlite3
import sys
import zlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_oxygen_citation_paths")


def test_aerobe_has_distinct_keyword_and_structured_field_rules(reader):
    record = {
        "General": {"@ref": 4, "keywords": ["obligate aerobe", "AEROBE", "aerobe-like", " aerobe "]},
        "Physiology and metabolism": {"@ref": 5, "oxygen tolerance": [
            {"oxygen tolerance": "anaerobe", "@ref": 6},
            {"oxygen tolerance": " aerobe "},
            {"oxygen tolerance": "aerobe", "@ref": 7},
            {"oxygen tolerance": "facultative anaerobe", "@ref": 8},
        ]},
    }
    root = "/1/Physiology and metabolism/oxygen tolerance"
    assert list(reader.source_positions(record, 1, reader.AEROBIC_OBJECT)) == [
        ("keyword", "/1/General/keywords/1", 4),
        ("keyword", "/1/General/keywords/3", 4),
        ("structured", f"{root}/1/oxygen tolerance", 5),
        ("structured", f"{root}/2/oxygen tolerance", 7),
    ]
    assert list(reader.source_positions(record, 1)) == [
        ("structured", f"{root}/3/oxygen tolerance", 8)
    ]


def test_aerobe_physical_filter_respects_header_pilot_and_source(reader, tmp_path):
    header = "object\tpredicate\tprimary_knowledge_source\tsubject\n"
    sample = "{}\tbiolink:has_phenotype\tinfores:bacdive\t{}\n"
    payload = (header + sample.format(reader.AEROBIC_OBJECT, reader.PILOT_SUBJECTS[reader.AEROBIC_OBJECT])
               + sample.format(reader.DEFAULT_OBJECT, reader.PILOT)
               + sample.format(reader.AEROBIC_OBJECT, "strain:other")
               + sample.format(reader.AEROBIC_OBJECT, reader.PILOT).replace("infores:bacdive", "infores:other")
               ).encode()
    f = tmp_path / "edges.tsv"
    f.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    assert [r[0] for r in reader.edge_rows(f, digest, True, reader.AEROBIC_OBJECT)[1]] == [2]
    assert [r[0] for r in reader.edge_rows(f, digest, False, reader.AEROBIC_OBJECT)[1]] == [2, 4]


def test_native_anaerobe_excludes_obligate_and_facultative_terms(reader):
    record = {
        "General": {"@ref": 7, "keywords": ["obligate anaerobe", "anaerobe", "aerobe"]},
        "Physiology and metabolism": {"oxygen tolerance": [
            {"@ref": 7, "oxygen tolerance": "anaerobe"},
            {"@ref": 9, "oxygen tolerance": "anaerobe"},
            {"@ref": 2, "oxygen tolerance": "facultative anaerobe"},
        ]},
    }
    assert list(reader.source_positions(record, 1, reader.ANAEROBIC_OBJECT)) == [
        ("keyword", "/1/General/keywords/1", 7),
        ("structured", "/1/Physiology and metabolism/oxygen tolerance/0/oxygen tolerance", 7),
        ("structured", "/1/Physiology and metabolism/oxygen tolerance/1/oxygen tolerance", 9),
    ]


def test_facultative_aerobe_uses_exact_native_label_and_own_reference(reader):
    record = {
        "General": {"@ref": 10, "keywords": ["aerobe", "facultative anaerobe", "facultative aerobe"]},
        "Physiology and metabolism": {"oxygen tolerance": [
            {"@ref": 20, "oxygen tolerance": "facultative anaerobe"},
            {"@ref": 30, "oxygen tolerance": "facultative aerobe"},
        ]},
    }
    assert list(reader.source_positions(record, 2, reader.FACULTATIVE_AEROBIC_OBJECT)) == [
        ("keyword", "/2/General/keywords/2", 10),
        ("structured", "/2/Physiology and metabolism/oxygen tolerance/1/oxygen tolerance", 30),
    ]


def test_previous_oxygen_layer_counts_only_common_references(reader):
    from collections import defaultdict

    module = importlib.import_module("compare_bacdive_aerobe_pairs_1111_20261213")
    raw = (b"ordinal\toccurrence_id\trow_sha256\tdoi\treference_status\n"
           b"2\tocc2\th2\twork\tsame_doi_on_all_references\n"
           b"3\tocc3\th3\twork\tdoi_on_some_references\n")
    layers = defaultdict(set)
    module.add_common_references(layers, raw, "anaerobe")
    assert dict(layers) == {(2, "occ2", "h2", "work"): {"anaerobe"}}


@pytest.mark.parametrize(("endpoint", "index", "ref"), [
    ("METPO:1000609", 0, 10), ("METPO:1000610", 1, 20),
])
def test_aerotolerance_labels_do_not_overlap_by_substring(reader, endpoint, index, ref):
    record = {
        "General": {"@ref": 15, "keywords": ["aerotolerant", "microaerotolerant", "aerobe"]},
        "Physiology and metabolism": {"oxygen tolerance": [
            {"@ref": 10, "oxygen tolerance": "aerotolerant"},
            {"@ref": 20, "oxygen tolerance": "microaerotolerant"},
        ]},
    }
    assert list(reader.source_positions(record, 3, endpoint)) == [
        ("keyword", f"/3/General/keywords/{index}", 15),
        ("structured", f"/3/Physiology and metabolism/oxygen tolerance/{index}/oxygen tolerance", ref),
    ]


def test_aerotolerance_export_counts_distinct_agreements_and_numeric_memberships(reader):
    module = importlib.import_module("append_aerotolerance_citations_1114")
    row = {"ordinal": "1", "occurrence_id": "occ", "row_sha256": "hash", "doi": "work",
           "reference_status": "same_doi_on_all_references", "route": "structured", "prior_signed_layers": "",
           "prior_li_role": "", "eligible": "1", "mixed": "0", "public_m5": "0", "registered_m5": "0"}
    seen = set()
    counts = module.agreement_counts([dict(row, reference_status="doi_on_some_references"), row], seen)
    assert counts == {"work": [0, 1, 0, 1, 1] + [0] * 15}
    with pytest.raises(ValueError, match="Duplicate physical DOI"):
        module.agreement_counts([row], seen)


def test_second_layer_preserves_first_layer_baselines_and_cohort_counts(reader, tmp_path):
    import csv
    import io
    module = importlib.import_module("append_aerobe_citation_coverage_1112_20261214")
    columns = ["doi", *(f"aerobe_{family}_{group}" for group in module.GROUPS
                        for family in ("signed_union", "union_with_li_candidates"))]
    prefix = "\t".join(columns) + "\nkey\t100\t102\t5\t6\t3\t3\t1\t1\n"
    counts = {"key": {"keyword_only_eligible": 1, "additional_to_signed_eligible": 1,
                      "additional_to_signed_and_li_eligible": 0}}
    dest = tmp_path / "result.tsv"
    module.write_table(dest, csv.DictReader(io.StringIO(prefix), delimiter="\t"), counts, False, True)
    result = list(csv.DictReader(io.StringIO(dest.read_text()), delimiter="\t"))[0]
    assert list(result)[:len(columns)] == columns
    assert result["anaerobe_signed_union_eligible"] == "101"
    assert result["anaerobe_union_with_li_candidates_eligible"] == "102"
    assert result["anaerobe_signed_union_mixed"] == "5"
    assert result["anaerobe_signed_union_public_m5"] == "3"
    assert result["anaerobe_signed_union_registered_m5"] == "1"


def test_per_work_increment_distinguishes_all_routes_overlap_and_cohorts(reader):
    module = importlib.import_module("compare_bacdive_aerobe_pairs_1111_20261213")
    base = {"doi": "example", "route": "keyword", "reference_status": "same_doi_on_all_references",
            "prior_signed_layers": "", "prior_li_role": "", "eligible": 1,
            "mixed": 1, "public_m5": 0, "registered_m5": 0}
    rows = [
        base,
        dict(base, route="structured", prior_signed_layers="seven", public_m5=1, registered_m5=1),
        dict(base, route="keyword+structured", prior_li_role="both", public_m5=1),
        dict(base, route="structured", mixed=0),
        dict(base, reference_status="doi_on_some_references"),
        dict(base, doi="other", reference_status="multiple_dois"),
    ]
    assert list(module.increments(rows)) == [[
        "example", 1, 2, 1, 3, 2, 1, 1, 1, 2, 1, 0, 1, 1, 1, 0, 0, 1, 0, 0, 0,
    ]]


def test_two_table_publish_can_retry_after_second_table_failure(reader, tmp_path, monkeypatch):
    module = importlib.import_module("compare_bacdive_aerobe_pairs_1111_20261213")
    dest = tmp_path / "comparison"
    monkeypatch.setattr(sys, "argv", ["run", "--evidence", ".", "--source", "source",
                        "--classification", "class", "--mode", "pilot", "--out-dir", str(dest)])
    monkeypatch.setattr(module, "lookup", lambda *args: [])
    def interrupted(rows):
        raise OSError("simulated second table failure")
    with monkeypatch.context() as scoped:
        scoped.setattr(module, "increments", interrupted)
        with pytest.raises(OSError, match="second table"):
            module.main()
    assert not dest.exists()
    module.main()
    assert sorted(p.name for p in dest.iterdir()) == ["candidate-pairs.tsv", "per-doi-delta.tsv"]
    before = (dest / "per-doi-delta.tsv").read_bytes()
    with pytest.raises(FileExistsError):
        module.main()
    assert (dest / "per-doi-delta.tsv").read_bytes() == before


def test_roster_publish_retries_after_missing_key_validation(reader, tmp_path, monkeypatch):
    module = importlib.import_module("append_aerobe_citation_coverage_1112_20261214")
    dest, delta = tmp_path / "result.tsv", tmp_path / "delta"
    columns = ["doi", *(f"{family}_{group}" for group in module.GROUPS for family in
              ("signed_union_with_all_structured_products", "union_with_all_structured_products_and_li_candidates"))]
    header = "\t".join(columns) + "\n"
    prefix = (header + "example" + "\t0" * (len(columns) - 1) + "\n").encode()
    delta.write_bytes(b"doi\nmissing\n")
    monkeypatch.setattr(module, "check_cutoff", lambda root: None)
    monkeypatch.setattr(module, "checked_bytes", lambda path, digest: delta.read_bytes() if path == delta else prefix)
    with pytest.raises(ValueError, match="without a predecessor key"):
        module.materialize(tmp_path, delta, "registered", dest, False)
    assert not dest.exists()
    delta.write_bytes(b"doi\nexample\n")
    module.materialize(tmp_path, delta, "registered", dest, False)
    before = dest.read_bytes()
    assert len(before.splitlines()) == 2
    with pytest.raises(FileExistsError):
        module.materialize(tmp_path, delta, "registered", dest, False)
    assert dest.read_bytes() == before


@pytest.mark.parametrize("directory", [False, True])
def test_publication_preserves_destination_created_during_staging(reader, tmp_path, directory):
    module = importlib.import_module("compare_bacdive_aerobe_pairs_1111_20261213")
    dest = tmp_path / "result"
    with pytest.raises(FileExistsError):
        with module.staged_output(dest, directory=directory) as staging:
            if directory:
                (staging / "complete").write_text("new")
                dest.mkdir()
            else:
                staging.write_text("new")
                dest.write_text("keep")
    if directory:
        assert list(dest.iterdir()) == []
    else:
        assert dest.read_text() == "keep"


def test_parallel_witnesses_retain_their_own_references(reader):
    record = {
        "General": {"@ref": 15, "keywords": ["other", "facultative anaerobe"]},
        "Physiology and metabolism": {
            "oxygen tolerance": [
                {"@ref": [12, 22], "oxygen tolerance": "facultative anaerobe"},
                {"@ref": 33, "oxygen tolerance": "strict aerobe"},
            ]
        },
        "Reference": [{"@id": 12}, {"@id": 15}, {"@id": 12}],
    }
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE doi_occurrences(record_index,role,reference_pointer,normalized_doi)"
        )
        db.executemany(
            "INSERT INTO doi_occurrences VALUES(?,?,?,?)",
            [
                (2, "reference_doi", "/2/Reference/0", "10.1111/example"),
                (2, "bibliography_doi", "/2/Reference/1", "10.1111/other"),
                (3, "reference_doi", "/3/Reference/0", "10.1111/elsewhere"),
            ],
        )
        keyword, structured = reader.positions_with_citations(db, record, 2)
    assert keyword["pointer"] == "/2/General/keywords/1"
    assert keyword["references"] == [
        {"native_ref": 15, "numbered_items": [{"pointer": "/2/Reference/1", "typed_dois": []}]}
    ]
    assert structured["references"] == [
        {
            "native_ref": 12,
            "numbered_items": [
                {"pointer": "/2/Reference/0", "typed_dois": ["10.1111/example"]},
                {"pointer": "/2/Reference/2", "typed_dois": []},
            ],
        },
        {"native_ref": 22, "numbered_items": []},
    ]


def test_qualifies_only_named_values_and_inherits_local_parent(reader):
    record = {
        "General": {"description": "facultative anaerobe"},
        "Physiology and metabolism": {
            "@ref": 21,
            "oxygen tolerance": {
                "oxygen tolerance": ["obligate anaerobe", " facultative anaerobe "]
            },
        },
    }
    assert list(reader.source_positions(record, 8)) == [
        ("structured", "/8/Physiology and metabolism/oxygen tolerance/oxygen tolerance/1", 21)
    ]


def test_checked_scope_shards_use_occurrences(reader, tmp_path):
    bits = b"\x05"
    compressed = zlib.compress(bits)
    shard = tmp_path / "shard.zlib"
    shard.write_bytes(compressed)
    manifest = tmp_path / "scope.json"
    manifest.write_text(
        json.dumps(
            {
                "partitions": [
                    {
                        "first": 101,
                        "last": 103,
                        "file": shard.name,
                        "sha256": hashlib.sha256(compressed).hexdigest(),
                        "bitmap_sha256": hashlib.sha256(bits).hexdigest(),
                    }
                ]
            }
        )
    )
    expected = hashlib.sha256(manifest.read_bytes()).hexdigest()
    assert reader.selected_ordinals(manifest, [103, 101, 102], expected) == {101, 103}
    with pytest.raises(ValueError, match="Input differs"):
        reader.selected_ordinals(manifest, [103], "wrong")
    shard.write_bytes(zlib.compress(b"\x07"))
    with pytest.raises(ValueError, match="Invalid scope shard"):
        reader.selected_ordinals(manifest, [103], expected)


def test_verified_database_reads_only_the_pinned_main_file(reader, tmp_path):
    path = tmp_path / "citation.sqlite"
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE citation(id INTEGER)")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        db.execute("INSERT INTO citation VALUES (7)")
        db.commit()
        assert db.execute("SELECT id FROM citation").fetchall() == [(7,)]
        with reader.verified_database(path, expected) as frozen:
            assert frozen.execute("SELECT id FROM citation").fetchall() == []
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                frozen.execute("INSERT INTO citation VALUES (8)")
    finally:
        db.close()
    with pytest.raises(ValueError, match="Input differs"), reader.verified_database(path, expected):
        pass
