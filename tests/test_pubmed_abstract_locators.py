import hashlib
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"


def test_summary_consumes_verified_bytes_after_path_replacement(tmp_path):
    read = runpy.run_path(str(TOOLS / "summarize_bacdive_pubmed_abstract_locators.py"))[
        "verified_rows"
    ]
    path = tmp_path / "locators.tsv"
    original = b"pmid\tcount\n42\t2\n"
    expected = hashlib.sha256(original).hexdigest()
    path.write_bytes(original)
    rows = read(path, expected)
    path.write_bytes(b"pmid\tcount\n42\t1\n")
    assert list(rows) == [{"pmid": "42", "count": "2"}]
    with pytest.raises(ValueError, match="complete verified input"):
        read(path, expected)


def test_only_primary_sections_contribute_text():
    measure = runpy.run_path(str(TOOLS / "index_bacdive_pubmed_abstract_fields.py"))[
        "abstract_fields"
    ]
    article = ET.fromstring(
        "<PubmedArticle><MedlineCitation><Article><Abstract>"
        "<AbstractText>One <i>part</i>.</AbstractText><AbstractText>Two.</AbstractText>"
        "</Abstract></Article><OtherAbstract><AbstractText>Elsewhere.</AbstractText>"
        "</OtherAbstract></MedlineCitation></PubmedArticle>"
    )
    assert measure(article) == {
        "abstract_elements": 2,
        "abstract_characters": 13,
        "abstract_nonblank": 1,
        "abstract_text_sha256": hashlib.sha256(b"One part.\nTwo.").hexdigest(),
    }
