"""Verify bounded native projection and whole-member authentication on small fixtures."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from project_deposit_source_rows_20261211 import native_projection, selected_lines  # noqa: E402


def test_physical_selection_checks_the_entire_member(tmp_path):
    path = tmp_path / "rows.tsv"
    content = b"col\nselected\nlast\n"
    path.write_bytes(content)
    sha = hashlib.sha256(content).hexdigest()
    assert selected_lines(path, sha, lambda n, _: n == 2) == (b"col\n", [(2, b"selected\n")])
    path.write_bytes(content + b"extra\n")
    with pytest.raises(ValueError, match="member differs"):
        selected_lines(path, sha, lambda n, _: n == 2)


def test_numbered_paper_belongs_to_the_documented_reference():
    paper = "10.1234/example"
    native = {
        "General": {"BacDive-ID": 42},
        "Name and taxonomic classification": {},
        "External links": {"@ref": 90, "culture collection no.": "ABC 1"},
        "Reference": [{"@id": 90}, {"@id": 91, "doi/url": paper}],
        "unrelated": {"value": "excluded"},
    }
    mention = {
        "normalized_doi": paper,
        "reference_id": "91",
        "reference_pointer": "/3/Reference/1",
        "pointer": "/3/Reference/1/doi~1url",
    }
    selected = native_projection(3, native, mention)
    assert [[3, "Reference", 1, "doi/url"], paper] in selected
    assert [[3, "Reference", 0, "@id"], 90] in selected
    assert all(path[1] != "unrelated" for path, _ in selected)
    with pytest.raises(ValueError, match="native position differs"):
        native_projection(3, native, dict(mention, reference_id="90"))
