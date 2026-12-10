"""Check that the finite operator index inventory reports only real table headings."""

import subprocess
from pathlib import Path

import pytest

SCANNER = Path(__file__).resolve().parents[1] / "scripts/adhoc/inspect_native_census_index_headers_20261210.awk"
TABLE = "| Ordinal | Assessment SHA256 | unknown |\n| --- | --- | --- |\n| 5 | synthetic-value | artifact |\n"


def scan(document):
    return subprocess.run(["awk", "-f", str(SCANNER)], input=document, text=True, check=True,
                          capture_output=True).stdout.splitlines()


def test_closed_headings_exclude_case_rows_and_narrative():
    body = "5 | mixed pipe style\n| artifact | source extent | decision |\n| --- | --- | --- |\n| --- | --- | --- |\n"
    assert scan(TABLE + body + "\noperator paragraph\n") == [
        "table=1 columns=3 fields=ordinal,assessmentsha256,other", "tables=1",
    ]


def test_partially_recognized_headings_return_only_fixed_terms_in_dictionary_order():
    data = "| SHA-256 of enrolled original assessment | unrelated secret |\n| --- | --- |\n"
    assert scan(data) == ["table=1 columns=2 fields=terms:original+assessment+sha256,other", "tables=1"]


@pytest.mark.parametrize("document", [
    "````markdown\n" + TABLE + "```\n" + TABLE + "````\n",
    "~~~\n" + TABLE + "~~~\n",
    "| source extent | trailing prose\n| --- |\n",
    "    | source extent |\n    | --- |\n",
    "| case | process |\n| --- |\n",
    "ordinal | source\n--- | ---\n| artifact | source extent |\n| --- | --- |\n",
    "unstructured paragraph\n| artifact | source extent |\n| --- | --- |\n",
])
def test_examples_and_malformed_tables_are_not_counted(document):
    assert scan(document) == ["tables=0"]
