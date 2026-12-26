"""Regression fixtures for the December 9 ontology diagnostics and admission audit."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture()
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("audit_census_ontology_scope_20261209")


def test_admission_and_terminal_source_field(audit, monkeypatch, tmp_path):
    authority = importlib.import_module("find_release_merge_config_20261209")
    receipt = tmp_path / "receipt.json"
    receipt.write_text("{}")
    with pytest.raises(ValueError, match="acceptance receipt"):
        authority.release_authority(tmp_path, receipt)
    files = {}
    for index in range(14):
        path = tmp_path / f"{index}_edges.tsv"
        path.write_text("\t".join(audit.KEY_COLUMNS) + f"\na\tr\tb\t{index}\n")
        files[path.name] = dict(bytes=path.stat().st_size, sha256=audit.digest(path))
    receipt.write_text(json.dumps(dict(admitted_ontology_edge_files=files)))
    monkeypatch.setattr(audit, "AUTHORITY", audit.digest(receipt))
    (tmp_path / "extra_edges.tsv").write_text("unadmitted")
    paths = audit.admitted_files(tmp_path, receipt)
    rows = [b"a\tr\tb\t0\n", b"a\tr\tb\t13\r\n", b"a\tr\tb\t14\n", b"a\tr\tb\t\r\n"]
    data = tmp_path / "rows.parquet"
    pq.write_table(pa.table(dict(source_row=rows, occurrence_id=list("abcd"))), data)
    with duckdb.connect() as db:
        audit.transform_keys(db, paths, "ontology_keys")
        assert audit.validate_keys(db, "ontology_keys") == 14
        db.execute("CREATE TABLE ontology_sources AS SELECT DISTINCT primary_knowledge_source FROM ontology_keys")
        db.execute("CREATE TABLE candidates AS SELECT 'a' AS id")
        bins, seen = audit.counts(db, [str(data)], audit.KEY_COLUMNS)
        assert seen == {"a"}
        assert sum(b["occurrences"] for b in bins if b["ontology_tuple_match"]) == 2
        assert sum(b["occurrences"] for b in bins if b["missing_source_name"]) == 1
    path.write_bytes(path.read_bytes().replace(b"13", b"14"))
    with pytest.raises(ValueError, match="SHA-256"):
        audit.admitted_files(tmp_path, receipt)


@pytest.mark.parametrize("fault", ["duplicate", "blank", "null", "header", "ledger", "width", None])
def test_diagnostic_reconciliation(audit, monkeypatch, tmp_path, fault):
    helper = importlib.import_module("reconcile_ontology_key_sources_20261209")
    args = SimpleNamespace(census=tmp_path, keys=tmp_path / "keys.parquet",
                           candidates=tmp_path / "ids.json", transforms=tmp_path,
                           canary=None, output=tmp_path / "result.json")
    names = list(audit.KEY_COLUMNS)
    raw = b"q\tr\tb\ts\n" if fault != "width" else b"unmatched\tnarrow\n"
    part = tmp_path / "part.parquet"
    pq.write_table(pa.table(dict(source_row=[raw], occurrence_id=["id"])), part)
    manifest = tmp_path / "census-manifest.json"
    manifest.write_text(json.dumps(dict(source=dict(header=names), partitions=[
        dict(path=part.name, rows=1, sha256=audit.digest(part))])))
    args.candidates.write_text(json.dumps(dict(candidate_union_ids=["id"] * (2 if fault == "ledger" else 1))))
    folder = tmp_path / "ontologies"
    folder.mkdir()
    for n in range(18):
        header = names[:-1] + ["bad"] if fault == "header" and n == 1 else names
        source = "" if fault == "blank" else "s"
        (folder / f"{n}_edges.tsv").write_text("\t".join(header) + f"\nq\tr\tb\t{source}\n")
    key = dict(zip(names, ["a", "r", "b", None if fault == "null" else "s"], strict=True))
    pq.write_table(pa.Table.from_pylist([key] * (2 if fault == "duplicate" else 1)), args.keys)
    for pin, file in [("CENSUS", manifest), ("CANDIDATES", args.candidates), ("ONTOLOGY_KEYS", args.keys)]:
        monkeypatch.setattr(helper, pin, audit.digest(file))
    if fault:
        with pytest.raises(ValueError, match="Invalid|Missing|Malformed"):
            helper.reconcile(args)
        assert not args.output.exists()
    else:
        helper.reconcile(args)
        result = json.loads(args.output.read_bytes())
        assert result["distinct_transform_keys_in_symmetric_difference"] == {"m1_only": 1, "m5_only": 1}
        assert result["release_occurrences_matching_difference"][0]["historical_candidate_occurrences"] == 1
