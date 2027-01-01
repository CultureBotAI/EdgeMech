import importlib
from pathlib import Path

import pytest


def test_failed_publication_keeps_final_path_available_for_retry(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    module = importlib.import_module("rank_remaining_field_doi_witnesses_20261212")
    path = tmp_path / "reports" / "full"
    write = module.write_table
    rows = [{"example": "metadata"}]

    def fail_second(target, data):
        if target.name == "representatives.tsv":
            raise OSError("synthetic write failure")
        write(target, data)

    with monkeypatch.context() as patch:
        patch.setattr(module, "write_table", fail_second)
        with pytest.raises(OSError, match="synthetic write failure"):
            module.publish(path, rows, rows, {})
    assert not path.exists()
    assert not list(path.parent.iterdir())

    module.publish(path, rows, rows, {"source": "pin"})
    assert (path / "per-key.tsv").read_bytes() == b"example\nmetadata\n"
    assert (path / "representatives.tsv").read_bytes() == (path / "per-key.tsv").read_bytes()
    assert (path / "inputs.sha256").read_text() == "pin  source\n"
    with pytest.raises(FileExistsError):
        module.publish(path, [], [], {})
