"""A matching edge row alone does not authenticate the graph columns."""

import sys
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from stage_conditional_lpsn_publication_16814951_20261211 import read_release_row


def test_row_under_modified_header_is_rejected(tmp_path):
    row = b"lpsn:1\tdoi:10.example/work\n"
    path = tmp_path / "edges.tsv"
    path.write_bytes(b"subject\twrong_column\n" + row)
    with pytest.raises(ValueError, match="release header"):
        read_release_row(path, 1, sha256(row).hexdigest())
