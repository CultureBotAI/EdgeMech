"""Verify physical identity and native citation scopes in a small retained map."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import census727_retained_source_roles_20261211 as roles  # noqa: E402


@pytest.mark.parametrize("field", ["occurrence_id", "row_sha256"])
def test_reject_different_physical_identity(field):
    row = {"ordinal": 30, "occurrence_id": "urn:case:30", "row_sha256": "original"}
    with pytest.raises(ValueError, match="physical identity"):
        roles.checked_case({30: row}, {**row, field: "other"})


def test_selected_lpsn_record_and_separate_list_doi(tmp_path, monkeypatch):
    case = {
        "ordinal": 30,
        "occurrence_id": "urn:case:30",
        "row_sha256": "original",
        "primary_knowledge_source": "infores:lpsn",
        "attachments": [],
    }
    publication = {
        "ordinal": 30,
        "occurrence_id": "urn:case:30",
        "row_sha256": "original",
        "taxon": "lpsn:7",
        "publication": "doi:10.1234/work",
        "status": "exact",
    }
    maps = {
        roles.LPSN: {"originals": [dict(publication, ordinal=31), publication]},
        roles.LPSN_FIELDS: [
            {
                "id": 7,
                "publication_doi": "10.1234/work",
                "publication_pmid": 123,
                "ijsem_list_doi": "10.1234/list",
            }
        ],
    }
    for name, document in maps.items():
        data = json.dumps(document).encode()
        if name.endswith(".gz"):
            data = gzip.compress(data)
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        monkeypatch.setitem(roles.PINS, name, hashlib.sha256(data).hexdigest())

    roles.collect(tmp_path, {30: case})
    relation, taxon = case["attachments"]
    assert relation["evidence"] == publication
    assert [(r["role"], r["value"]) for r in taxon["roles"]] == [
        ("taxon_publication_doi", "10.1234/work"),
        ("taxon_publication_pmid", 123),
        ("ijsem_list_doi", "10.1234/list"),
    ]
