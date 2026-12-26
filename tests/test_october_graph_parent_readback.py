"""The October graph lookup verifies full members and counts every selected taxonomic parent."""

import hashlib
import importlib
from io import BytesIO
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("read_october18_taxonomic_parent_artifact_20261209")


def test_selected_parent_and_deposit_link_scope(reader):
    record = reader.RECORD
    deposit = sorted(reader.DEPOSITS)[0]
    content = b"subject\tpredicate\tobject\textra\n" + b"".join(
        b"\t".join(cells) + b"\t\n"
        for cells in [
            (record, b"biolink:subclass_of", b"NCBITaxon:216400"),
            (deposit, b"biolink:subclass_of", b"NCBITaxon:99"),
            (record, b"biolink:close_match", deposit),
            (b"other", b"biolink:subclass_of", b"NCBITaxon:216400"),
        ]
    )
    pin = hashlib.sha256(content).hexdigest()
    one = reader.scan(BytesIO(content), "edges.tsv", {record}, pin)
    assert [r[0] for r in one["ncbi_parent_rows"]] == [1]
    assert one["deposit_links"] == []
    both = reader.scan(BytesIO(content), "edges.tsv", {record, deposit}, pin)
    assert [r[0] for r in both["ncbi_parent_rows"]] == [1, 2]
    assert [r[0] for r in both["deposit_links"]] == [3]
    with pytest.raises(ValueError, match="complete member digest"):
        reader.scan(
            BytesIO(content.replace(b"other", b"another")), "edges.tsv", {record, deposit}, pin
        )


def test_duplicate_and_missing_selected_nodes_refuse(reader):
    header = b"id\tcategory\tname\textra\n"
    row = reader.RECORD + b"\tbiolink:OrganismTaxon\tstrain\t\n"
    for count in [0, 2]:
        data = header + row * count
        with pytest.raises(ValueError, match="one node per subject"):
            reader.scan(
                BytesIO(data), "nodes.tsv", {reader.RECORD}, hashlib.sha256(data).hexdigest()
            )
