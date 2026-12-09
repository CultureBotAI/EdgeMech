import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/compare_lpsn_phase_one_projection_20261209.py"
)
spec = importlib.util.spec_from_file_location("lpsn_projection", SCRIPT)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    args = SimpleNamespace(
        producer=tmp_path / "edges.tsv",
        finalizer=tmp_path / "finalizer.json",
        projection=tmp_path / "projection.parquet",
        duckdb="duckdb",
        occurrence="target",
        full=True,
    )
    other = ("other", "p", "o", "r", "ks", "k", "a", "")
    selected = ("target", "p", "o", "r", "ks", "k", "a", "")
    lines = ["\t".join(row) for row in (reader.FIELDS, other, selected, other)]
    args.producer.write_bytes(("\n".join(lines) + "\n").encode())
    args.projection.write_bytes(b"fixture")
    args.finalizer.write_text(
        json.dumps(
            {
                "tsv_quoting": "none",
                "members": {"edges.tsv": {"sha256": reader.sha(args.producer.read_bytes())}},
            }
        )
    )
    monkeypatch.setattr(
        reader, "PINS", {name: reader.sha(getattr(args, name).read_bytes()) for name in reader.PINS}
    )
    rows = [
        {"id": ident, "ordinal": n, "global_ordinal": n + 10, "fields": list(row)}
        for n, (ident, row) in enumerate(
            (("target", selected), ("other-1", other), ("other-2", other)), 1
        )
    ]
    monkeypatch.setattr(
        reader,
        "projection_rows",
        lambda cli, path, selector: (
            row for row in rows if selector is None or row["id"] == selector
        ),
    )
    return args, rows


def test_preserves_ordinal_spaces_and_duplicate_multiplicity(inputs):
    args, rows = inputs
    result = reader.compare(args)
    assert result["selected"]["ordinal"] == 1
    assert [row["ordinal"] for row in result["physical_matches"]] == [2]
    assert result["comparison"]["physical_only_with_multiplicity"] == 0
    assert result["comparison"]["projection_only_with_multiplicity"] == 0
    rows[2]["fields"] = rows[0]["fields"]
    changed = reader.compare(args)["comparison"]
    assert changed["physical_only_with_multiplicity"] == 1
    assert changed["projection_only_with_multiplicity"] == 1
    assert changed["selected_tuple_multiplicity_in_projection"] == 2


def test_source_hash_mismatch_rejected(inputs):
    args, _ = inputs
    args.producer.write_bytes(args.producer.read_bytes().replace(b"other", b"OTHER"))
    with pytest.raises(ValueError, match="Unexpected file digest"):
        reader.compare(args)


def test_both_queries_consume_same_private_verified_snapshot(inputs, monkeypatch):
    args, _ = inputs
    query = reader.projection_rows
    opened = []

    def inspect_snapshot(cli, path, selector):
        assert path != args.projection
        for name, digest in reader.PINS.items():
            member = path.parent / name
            assert member.stat().st_mode & 0o777 == 0o400
            assert reader.sha(member.read_bytes()) == digest
        opened.append(path)
        return query(cli, path, selector)

    monkeypatch.setattr(reader, "projection_rows", inspect_snapshot)
    reader.compare(args)
    assert len(opened) == 2 and opened[0] == opened[1]
    assert not opened[0].exists()


def test_repeated_original_rejected(inputs):
    args, rows = inputs
    rows[2]["ordinal"] = rows[1]["ordinal"]
    with pytest.raises(ValueError, match="Repeated ID or ordinal"):
        reader.compare(args)
