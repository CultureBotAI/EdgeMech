"""Column names and native TSV values must come from the authenticated byte stream."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import replay_plantarum_shape_candidate_20261209 as replay


def test_swapped_edge_columns_rejected_before_original_row_read(tmp_path, monkeypatch):
    folder = tmp_path / "data/merged/20260929"
    folder.mkdir(parents=True)
    manifest = b"example"
    (folder / "manifest.json").write_bytes(manifest)
    monkeypatch.setattr(replay, "RELEASE_MANIFEST", replay.sha(manifest))
    monkeypatch.setattr(replay, "EDGE_HEADER", replay.sha(b"subject\tpredicate\tobject\n"))
    (folder / "merged-kg_edges.tsv").write_bytes(b"object\tpredicate\tsubject\nA\tR\tB\n")
    with pytest.raises(ValueError, match="edge header"):
        replay.original_edge(tmp_path)


def test_taxon_row_needs_matching_column_order(tmp_path, monkeypatch):
    folder = tmp_path / "data/transformed/ontologies"
    folder.mkdir(parents=True)
    path = folder / "ncbitaxon_nodes.tsv"
    header = b"id\tcategory\tname\n"
    row = f"{replay.TAXON}\tbiolink:OrganismTaxon\t{replay.NAME}\n".encode()
    monkeypatch.setattr(replay, "NODE_HEADER", replay.sha(header))
    monkeypatch.setattr(replay, "NODE_LINE", replay.sha(row))
    path.write_bytes(header + row)
    assert replay.taxon_input(tmp_path) == header + row
    path.write_bytes(b"name\tcategory\tid\n" + row)
    with pytest.raises(ValueError, match="taxonomy header"):
        replay.taxon_input(tmp_path)


def test_native_values_and_hash_use_the_same_read(tmp_path, monkeypatch):
    path = tmp_path / "edges.tsv"
    original = b"subject\tobject\nA\tB\n"
    changed = b"subject\tobject\nB\tA\n"
    path.write_bytes(original)
    read_bytes = Path.read_bytes

    def replace_after_read(p):
        data = read_bytes(p)
        p.write_bytes(changed)
        return data

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    assert replay.native_rows(path, replay.sha(original)) == [{"subject": "A", "object": "B"}]
    with pytest.raises(ValueError, match="Different native producer output"):
        replay.native_rows(path, replay.sha(original))
