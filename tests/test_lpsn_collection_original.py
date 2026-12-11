"""Regression checks for the two catalogue identities and their distinct bibliography."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from project_lpsn_collection_original_20261211 import (  # noqa: E402
    check_deposit,
    digest,
    selected_record,
)

HEADER = b"record_no,genus_name,sp_epithet,subsp_epithet,nomenclatural_type,reference\r\n"
OTHER = b'4,Other,name,,OTHER 99,"other\r\nentry"\r\n'
ROW = b'9,Test,one,,CVT 55,"A title\r\nwith two lines"\r\n'


def test_multiline_selected_source_position():
    row = selected_record(HEADER + OTHER + ROW, "9")
    assert (row["first_line"], row["last_line"], row["row_sha256"]) == (4, 5, digest(ROW))


def test_duplicate_registry_id_is_ambiguous():
    with pytest.raises(ValueError):
        selected_record(HEADER + ROW + ROW, "9")


def example():
    row = selected_record(HEADER + OTHER + ROW, "9")
    archive = dict(id=9, category="species", full_name="Test one", type_strain_names=["CVT 55"],
                   publication_text="A title\r\nwith two lines", publication_kind="original",
                   publication_doi="10.1234/example", publication_pmid=42, ijsem_list_doi="10.1234/list")
    return row, archive, ["lpsn:9", "kgmicrobe.strain:CVT-55"], "Test one", (re.compile(";"), re.compile(r"CVT \d+"))


def test_taxon_article_and_list_remain_separate_from_the_deposit():
    roles = check_deposit(*example())
    assert roles["archive_deposit_pointer"] == "/type_strain_names/0"
    assert roles["enclosing_taxon_publication"]["publication_doi"] == "10.1234/example"
    assert roles["separate_list"]["ijsem_list_doi"] == "10.1234/list"


@pytest.mark.parametrize("key,value", [("id", 9.0), ("type_strain_names", ["CVT 77"]), ("publication_pmid", False),
                                       ("type_strain_names", ["CVT 55", "CVT 55"]), ("publication_text", "another work")])
def test_discordant_archive(key, value):
    row, archive, *rest = example()
    with pytest.raises(ValueError):
        check_deposit(row, archive | {key: value}, *rest)


@pytest.mark.parametrize("deposits", [{"CVT 55": "something"}, ["CVT 55", False], "CVT 55"])
def test_deposit_source_is_a_json_list_of_strings(deposits):
    row, archive, *rest = example()
    with pytest.raises(ValueError, match="list of literal deposit names"):
        check_deposit(row, archive | {"type_strain_names": deposits}, *rest)
