"""Guard field-parent scope, empty publication cells and the one-original control."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import extend_authored_field_worklist_201_20261211 as reader  # noqa: E402


def test_reference_and_bibliography_keep_their_own_identifiers():
    raw = {"Reference": [{"@id": 4, "doi/url": "paper"}],
           "External links": {"literature": {"DOI": "paper", "Pubmed-ID": "42"}}}
    ref = reader.value_at(raw, 10, "/10/Reference/0")
    bib = reader.value_at(raw, 10, "/10/External links/literature")
    assert reader.value_at(raw, 10, "/10/Reference/0/doi~1url") == bib["DOI"]
    assert reader.pmids(ref) == {}
    assert reader.pmids(bib) == {"Pubmed-ID": "42"}
    with pytest.raises(ValueError, match="outside"):
        reader.value_at(raw, 9, "/10/Reference/0")


def test_empty_trailing_publication_is_preserved():
    assert reader.tsv_row(b"subject\tpublications\n", b"species\t\n") == {"subject": "species", "publications": ""}
    with pytest.raises(ValueError):
        reader.tsv_row(b"subject\tpublications\n", b"species\n")


def test_bad_control_fails_before_opening_any_cohort(tmp_path):
    path = tmp_path / "pilot.json"
    path.write_bytes(b"wrong")
    path.chmod(0o600)
    with pytest.raises(ValueError, match="digest differs"):
        reader.run(tmp_path, tmp_path, tmp_path, path)
    path.chmod(0o644)
    with pytest.raises(ValueError, match="private regular"):
        reader.run(tmp_path, tmp_path, tmp_path, path)
    alias = tmp_path / "alias.json"
    alias.symlink_to(path)
    with pytest.raises(OSError):
        reader.run(tmp_path, tmp_path, tmp_path, alias)


def test_pilot_uses_only_its_own_release_row(tmp_path, monkeypatch):
    index = {"rows": [{"ordinal": reader.UREA}, {"ordinal": reader.PILOT}, {"ordinal": 99}]}
    monkeypatch.setattr(reader, "read_json", lambda path, sha: index if sha == reader.INDEX else {})
    monkeypatch.setattr(reader, "validate_holdings", lambda holdings: None)
    monkeypatch.setattr(reader, "compare", lambda *args: {})

    def observe(root, census, raw, rows):
        assert rows == [{"ordinal": reader.PILOT}]
        return {reader.PILOT: {"field_bindings": {}}}

    monkeypatch.setattr(reader, "new_cases", observe)
    assert reader.run(tmp_path, tmp_path, tmp_path, None)["case"] == {"field_bindings": {}}
