import importlib.util
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/adhoc/collection_link_decisions_20261227.py"
spec = importlib.util.spec_from_file_location("collection_link_decisions", SCRIPT)
links = importlib.util.module_from_spec(spec)
spec.loader.exec_module(links)

PAIR = ("Type strains are AB1 (=KCTC 11111=MCCC 1H00001) and "
        "CD2 (KCTC 22222=MCCC 1H00002), respectively.")


def test_table_holds_every_decision_once():
    rows = links.read_table()
    assert Counter(row["decision"] for row in rows) == links.EXPECTED
    assert len({row["ordinal"] for row in rows}) == len(rows) == 72


def test_every_link_matches_its_release_row():
    assert {r["ordinal"]: p for r in links.read_table() if (p := links.row_problems(r))} == {}


@pytest.mark.parametrize("field,value", [
    ("object", "kgmicrobe.strain:KCTC-1"), ("subject", "lpsn:1"), ("ordinal", "1"),
])
def test_a_changed_link_no_longer_matches_its_release_row(field, value):
    assert links.row_problems({**links.read_table()[0], field: value})


def test_only_corrected_and_superseded_links_name_another_number():
    for row in links.read_table():
        assert bool(row["supported_object"]) == (row["decision"] in {"correct", "superseded"})
        assert row["supported_object"] != row["object"]


@pytest.mark.parametrize("strain,label,expected", [
    ("AB1", "KCTC 11111", True), ("AB1", "MCCC 1H00001", True),
    ("CD2", "MCCC 1H00002", True), ("AB1", "MCCC 1H00002", False),
    ("AB1", "KCTC 22222", False), ("CD2", "MCCC 1H00001", False),
    ("AB1", "MCCC 1H0000", False), ("B1", "KCTC 11111", False),
])
def test_a_number_is_joined_only_to_its_own_strain(strain, label, expected):
    assert links.states_deposit(PAIR, strain, label) is expected


def test_bacdive_page_must_show_the_same_record_strain_and_number():
    row = {"decision": "release_from_hold", "strain": "AB1", "name": "Genus alba",
           "printed_label": "MCCC 1H00001", "subject": "kgmicrobe.strain:bacdive_7",
           "object": "kgmicrobe.strain:MCCC-1H00001"}
    paper = "Genus alba. " + PAIR
    page = "<h1>Genus alba (MCCC 1H00001, AB1)</h1><p>BacDive ID 7 Type strain</p>"
    assert links.paper_problems(row, paper, page) == []
    for old, new in (("ID 7", "ID 77"), ("AB1", "CD2"), ("1H00001", "1H00002"), ("alba", "nigra")):
        assert len(links.paper_problems(row, paper, page.replace(old, new))) == 1


def test_a_correction_must_name_both_numbers_and_the_species():
    row = {"decision": "superseded", "strain": "", "name": "Genus alba", "subject": "lpsn:1",
           "printed_label": "KCTC 11111", "object": "kgmicrobe.strain:KCTC-11111",
           "supported_object": "kgmicrobe.strain:KCTC-11112"}
    said = "the KCTC number of the type strain of Genus alba Xu 2024 is 11112 and not 11111 as listed"
    assert links.paper_problems(row, said, "") == []
    assert links.paper_problems(row, said.replace("11112", "11113"), "")
    assert links.paper_problems(row, said.replace("Genus alba", "Genus nigra"), "")
