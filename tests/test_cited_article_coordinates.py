"""Check reference ownership and bibliographic lead screening, 2026-12-12."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_cited_article_coordinates_20261212 import cited_records, coordinates  # noqa: E402


def test_reference_doi_stays_with_its_own_reference_and_source_pointer():
    article = {
        "DOI": "10.9999/host",
        "reference": [
            {"article-title": "Only on the sibling", "volume": "10"},
            {"DOI": "10.8888/cited", "year": "1982", "unstructured": "First author. A citation."},
        ],
    }
    source = {"status": 200, "body": {"status": "ok", "message-type": "work", "message": article}}
    ((ptr, row, text),) = cited_records(json.dumps(source).encode())
    assert ptr == "/body/message/reference/1"
    assert row["citing_doi"] == "10.9999/host" and row["cited_doi"] == "10.8888/cited"
    assert row["volume"] is None and row["title"] is None
    assert text == "first author a citation"


def test_coordinates_require_all_three_fields_and_retain_page_prefixes():
    assert coordinates("2021", "B", "S107–S120") == ("2021", "b", "s107")
    assert coordinates("2021", "", "S107") is None
    assert coordinates("2021?", "B", "S107") is None


def test_compound_first_pages_and_empty_normalized_volume():
    assert coordinates("2021", " 55 ", "423.1–430") == ("2021", "55", "423.1")
    assert coordinates("2021", "55", "423.2") == ("2021", "55", "423.2")
    assert coordinates("2021", "55", "423, 426-430") == ("2021", "55", "423")
    assert coordinates("2021", "55", "423/2") is None
    assert coordinates("2021", "  ", "423") is None
