"""Check native rank rows and the source roles of the two archived references."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from project_lpsn_rank_parent_20261211 import rank_parents, registry_projection  # noqa: E402

HEADER = b"record_no,genus_name,sp_epithet,subsp_epithet,nomenclatural_type,reference\r\n"
CHILD = b'12,Example,one,,,"Approved\r\nlist"\r\n'
PARENT = b'8,Example,,,,"Approved\r\nlist"\r\n'


def records():
    raw = [{"id": 12, "full_name": "Example one", "category": "species", "lpsn_parent_id": 8},
           {"id": 8, "full_name": "Example", "category": "genus", "lpsn_parent_id": 1}]
    for rec in raw:
        rec.update(ijsem_list_kind="Approved Lists", ijsem_list_text="Approved\r\nlist",
                   ijsem_list_doi="10.1234/list", publication_text="Different work", publication_kind="effective")
    return raw


def test_registry_parent_and_list_roles():
    native = rank_parents(HEADER + CHILD + PARENT, ["12", "8"])
    assert [(item["first_line"], item["last_line"]) for item in native] == [(2, 3), (4, 5)]
    projected = registry_projection(records(), native)
    assert projected[0]["lpsn_parent_id"] == projected[1]["id"]
    assert all("publication_doi" not in item and item["ijsem_list_doi"] == "10.1234/list" for item in projected)


def test_another_registry_id_with_same_genus_rank():
    with pytest.raises(ValueError, match="Ambiguous"):
        rank_parents(HEADER + CHILD + PARENT + PARENT.replace(b"8,", b"9,"), ["12", "8"])


@pytest.mark.parametrize(("field", "value"), [("lpsn_parent_id", "8"), ("lpsn_parent_id", 9),
                                              ("ijsem_list_text", "Different reference")])
def test_differing_native_pointer_or_citation(field, value):
    source = records()
    source[0][field] = value
    with pytest.raises(ValueError):
        registry_projection(source, rank_parents(HEADER + CHILD + PARENT, ["12", "8"]))
