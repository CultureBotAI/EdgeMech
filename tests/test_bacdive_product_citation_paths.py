"""Check signed source matching, alternative owners and frozen identity before counting DOIs."""

import hashlib
import importlib
import json
import sqlite3
import zlib
from contextlib import closing, nullcontext
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("bacdive_product_citation_paths")


@pytest.mark.parametrize("predicate_first", [False, True])
def test_sign_object_and_source_on_physical_rows(reader, tmp_path, predicate_first):
    edge = "METPO:2000202\tCHEBI:30089\tinfores:bacdive"
    data = (
        "\n".join(
            [
                "predicate\tobject\tprimary_knowledge_source\tdescription",
                edge + "\t",
                "METPO:2000222\tCHEBI:16236\tinfores:bacdive\t",
                edge.replace("infores:bacdive", "infores:metatraits") + "\t",
                edge.replace("CHEBI:30089", "CHEBI:99999") + "\t",
            ]
        )
        + "\n"
    )
    if not predicate_first:
        data = "".join(
            ("subject" if i == 0 else "strain") + "\t" + row
            for i, row in enumerate(data.splitlines(keepends=True))
        )
    payload = data.encode()
    path = tmp_path / "edges.tsv"
    path.write_bytes(payload)
    _, rows = reader.product_rows(path, hashlib.sha256(payload).hexdigest())
    assert [row[0] for row in rows] == [2, 3]
    _, expanded = reader.product_rows(path, hashlib.sha256(payload).hexdigest(), all_products=True)
    assert [row[0] for row in expanded] == [2, 3, 5]
    with pytest.raises(ValueError, match="Wrong edge stream"):
        reader.product_rows(path, "incorrect")


def test_resolve_all_alternatives_even_if_one_is_unlinked(reader):
    record = {
        "Physiology and metabolism": [
            {
                "@ref": 77,
                "metabolite utilization": {"Chebi-ID": 30089, "production": "yes"},
                "metabolite production": [
                    {"@ref": [1, 2], "Chebi-ID": 30089, "production": "yes"},
                    {"@ref": 3, "Chebi-ID": "30089", "production": "yes"},
                    {"@ref": 77, "Chebi-ID": 30089, "production": "no"},
                    {"@ref": 77, "Chebi-ID": 16236, "production": "yes"},
                ],
            },
            {"@ref": 77, "metabolite production": {"Chebi-ID": 30089, "production": "yes"}},
        ],
        "Reference": [{"@id": 1}, {"@id": 1}, {"@id": 2}, {"@id": 3}],
    }
    fields = list(reader.matched_positions(record, 5, "CHEBI:30089", "yes"))
    assert len(fields) == 3
    assert fields[0][0] == "/5/Physiology and metabolism/0/metabolite production/0"
    assert fields[-1][0] == "/5/Physiology and metabolism/1/metabolite production"
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE doi_occurrences(record_index,role,reference_pointer,normalized_doi)"
        )
        db.executemany(
            "INSERT INTO doi_occurrences VALUES (5,?,?,?)",
            [
                ("reference_doi", "/5/Reference/0", "first-only"),
                ("reference_doi", "/5/Reference/0", "in-both"),
                ("reference_doi", "/5/Reference/1", "in-both"),
                ("reference_doi", "/5/Reference/2", "co-cited"),
                ("reference_doi", "/5/Reference/3", "co-cited"),
                ("bibliography_doi", "/5/Reference/0", "unrelated"),
            ],
        )
        positions = reader.resolve_position_references(
            db, record, 5, [("production", path, item.get("@ref")) for path, item in fields]
        )
    assert positions[-1]["references"] == [{"native_ref": None, "numbered_items": []}]
    assert reader.work_sets([{"positions": positions[:1]}]) == (
        ["co-cited", "first-only", "in-both"],
        ["co-cited", "in-both"],
    )
    assert reader.work_sets([{"positions": positions[:2]}])[1] == ["co-cited"]
    assert reader.work_sets([{"positions": positions}])[1] == []
    assert reader.work_sets([{"positions": positions[:1]}, {"positions": []}])[1] == []
    assert reader.work_sets([]) == ([], [])


def test_field_map_keeps_nonqualifying_row_and_rejects_wrong_identity(reader):
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,family,"
            "qualification,sole_or_all)"
        )
        db.execute("INSERT INTO lookup VALUES(9,'one','digest','work','family','ambiguous',0)")
        assert reader.earlier_rows(db, 9, "one", "digest")[0]["sole_or_all"] == 0
        with pytest.raises(ValueError, match="physical identity"):
            reader.earlier_rows(db, 9, "two", "digest")


def test_all_endpoint_cli_preserves_duplicates_and_unmatched_rows(reader, tmp_path, monkeypatch):
    def save(relative, payload):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()

    monkeypatch.setattr(reader, "MANIFEST_SHA", save(Path(reader.RELEASE).with_name("manifest.json"), b"{}"))
    header = "subject\tpredicate\tobject\trelation\tprimary_knowledge_source\tpublications\n"
    physical = "kgmicrobe.strain:bacdive_7\tMETPO:2000202\tCHEBI:888\tR:1\tinfores:bacdive\t\n"
    unmatched = physical.replace("CHEBI:888", "example:unmapped")
    edges = (header + physical + physical + unmatched + physical).encode()
    pins = {name: save(name, edges) for name in (reader.RELEASE, reader.PRODUCER)}
    scope_dir = Path(reader.SCOPE).parent
    bits = b"\x07"  # The fourth physical duplicate is ineligible.
    part = {"first": 1, "last": 4, "file": "part.zlib",
            "sha256": save(scope_dir / "part.zlib", zlib.compress(bits)),
            "bitmap_sha256": hashlib.sha256(bits).hexdigest()}
    pins[reader.SCOPE] = save(reader.SCOPE, json.dumps({"partitions": [part]}).encode())
    native = {
        "General": {"BacDive-ID": 7, "keywords": ["unmapped"], "@ref": 42},
        "Physiology and metabolism": {
            "metabolite production": {"Chebi-ID": 888, "production": "yes", "@ref": 3}
        },
        "Reference": {"@id": 3},
    }
    native_hash = save("data/raw/bacdive_strains.json", json.dumps([native]).encode())
    source = importlib.import_module("verify_bacdive_citation_sidecars_20261208")
    monkeypatch.setattr(source, "RAW_SHA", native_hash)
    monkeypatch.setattr(reader, "RAW_SHA", native_hash)
    for file, ddl in [
        (reader.CATALOG, "CREATE TABLE doi_occurrences(record_index,role,reference_pointer,normalized_doi)"),
        (reader.FIELD_MAP, "CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,family,qualification,sole_or_all)"),
    ]:
        path = tmp_path / file
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.execute(ddl)
            if file == reader.CATALOG:
                db.execute("INSERT INTO doi_occurrences VALUES(0,'reference_doi','/0/Reference','work')")
            db.commit()
        pins[file] = hashlib.sha256(path.read_bytes()).hexdigest()
    monkeypatch.setattr(reader, "PINS", pins)
    args = ["--kg", str(tmp_path), "--evidence", str(tmp_path), "--all-products"]
    one = tmp_path / "one.json"
    reader.main([*args, "--pilot-ordinal", "2", "--out", str(one)])
    pilot = json.loads(one.read_bytes())
    full = tmp_path / "full.json"
    reader.main([*args, "--out", str(full)])
    result = json.loads(full.read_bytes())
    assert result["physical"] == 4 and result["eligible"] == 3
    assert result["by_signed_predicate"] == {"METPO:2000202": 3, "METPO:2000222": 0}
    assert result["work_counts"]["conservative_dois"] == {"originals": 2, "pairs": 2, "works": 1}
    first, second, other = result["rows"]
    assert first["row_sha256"] == second["row_sha256"]
    assert first["occurrence_id"] != second["occurrence_id"]
    assert len(second["producer_rows"]) == 3
    assert pilot["rows"] == [second] and second["ordinal"] == 2
    assert other["matching_fields"] == 0 and other["candidate_dois"] == []
    with pytest.raises(ValueError, match="outside the frozen scope"):
        reader.main([*args, "--pilot-ordinal", "4", "--out", str(tmp_path / "ineligible")])
    with pytest.raises(ValueError, match="Missing pilot ordinal"):
        reader.main([*args, "--pilot-ordinal", "6", "--out", str(tmp_path / "absent")])


def test_1111_comparison_deduplicates_roles_and_joins_exact_identity(reader, tmp_path, monkeypatch):
    tool = importlib.import_module("compare_structured_product_pairs_1111_20261213")
    row = {"ordinal": 1, "occurrence_id": "occ", "row_sha256": "digest",
           "conservative_dois": ["a", "b", "c"], "existing_strict_dois": ["a"]}
    path = tmp_path / "report.json"
    path.write_text(json.dumps({"rows": [row]}))
    monkeypatch.setattr(tool, "REPORT_SHA", hashlib.sha256(path.read_bytes()).hexdigest())
    layers = {(1, "occ", "digest", "a"): {"pigment"}, (1, "other", "digest", "b"): {"oxygen"}}
    li = {(1, "occ", "digest", "c"): "single_structured_production"}
    monkeypatch.setattr(tool, "preceding_layers", lambda root: (layers, li))
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE cohort(co,o,occ,h)")
        db.executemany("INSERT INTO cohort VALUES(?,1,?,?)",
                       [("combined", "occ", "digest"), ("public_origin", "occ", "wrong")])
        db.execute("CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,family,qualification,sole_or_all)")
        db.execute("INSERT INTO lookup VALUES (1,'occ','digest','a','family','single',1)")
        monkeypatch.setattr(tool, "verified_database", lambda *args: nullcontext(db))
        rows = list(tool.compare(tmp_path, path))
        assert [r[3:] for r in rows] == [
            ("a", "pigment,seven", "", 0, 0, 1, 0, 0),
            ("b", "", "", 1, 1, 1, 0, 0),
            ("c", "", "single_structured_production", 1, 0, 1, 0, 0),
        ]
        with pytest.raises(ValueError, match="No unique pilot"):
            list(tool.compare(tmp_path, path, 2))
