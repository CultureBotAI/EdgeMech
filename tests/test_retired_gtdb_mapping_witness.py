"""Physical line and raw-byte checks for the December 11 GTDB mapping readback."""
import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from inspect_retired_gtdb_mapping_20261211 import get_row  # noqa: E402


def test_distinguishes_adjacent_originals_with_same_displayed_endpoints(tmp_path):
    p = tmp_path / "input.gz"
    row = b"same\tmerged\tretired\r\n"
    p.write_bytes(gzip.compress(b"source\ttarget\toriginal\r\nsame\tmerged\t\r\n" + row))
    fields, raw = get_row(p, 2, gzip.open)
    assert fields == {"source": "same", "target": "merged", "original": "retired"}
    assert raw == row


@pytest.mark.parametrize("bad", [b"a\ta\nx\ty\n", b"\n", b"a\tb\nonly-one\n"])
def test_refuses_ambiguous_or_malformed_input(tmp_path, bad):
    p = tmp_path / "input.tsv"
    p.write_bytes(bad)
    with pytest.raises(ValueError):
        get_row(p, 1)
