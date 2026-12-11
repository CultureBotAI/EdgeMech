"""The one-case source packet binds its published column labels as well as row bytes."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from prepare_environment_sibling_6606357_20261211 import digest, original_line  # noqa: E402


def test_correct_row_under_wrong_header_is_rejected(tmp_path):
    source = tmp_path / "edges.tsv"
    header, row = b"first\tsecond\n", b"a\tb\n"
    source.write_bytes(header + row)
    assert original_line(source, 1, digest(row), digest(header)) == header + row
    source.write_bytes(b"second\tfirst\n" + row)
    with pytest.raises(ValueError, match="header digest"):
        original_line(source, 1, digest(row), digest(header))
