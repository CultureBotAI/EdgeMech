"""Keep Madin's contextual references distinct from deposited MED article identifiers."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from locate_madin_compendium_abstracts_20261212 import private_bytes, save_once, source_hits


def hits(records, result_type="core"):
    page = {"request": {"resultType": result_type}, "resultList": {"result": records}}
    return list(source_hits(page, {"10.1/match"}, "source.json", "pin"))


def test_exact_med_article_fields_only():
    article = {"doi": "10.1/MATCH", "source": "MED", "pmid": "17", "id": "17", "title": "Example",
               "abstractText": "The sampling site."}
    rows = hits([dict(article, doi="10.1/other", references=[{"doi": "10.1/match"}]),
                 dict(article, source="PMC"), article], result_type="CORE")
    assert len(rows) == 1
    key, row = rows[0]
    assert (key, row["deposited_doi"], row["result_index"]) == ("10.1/match", "10.1/MATCH", 2)
    assert row["abstract_sha256"] == hashlib.sha256(b"The sampling site.").hexdigest()


def test_metadata_and_mismatched_record_ids():
    item = {"doi": "10.1/match", "source": "MED", "pmid": "1", "id": "1", "title": "Example"}
    assert hits([item])[0][1]["abstract_sha256"] is None
    with pytest.raises(ValueError, match="MED identifiers"):
        hits([dict(item, id="2")])
    with pytest.raises(ValueError, match="CORE"):
        hits([item], "lite")


def test_repeated_private_output_and_unsafe_existing_paths(tmp_path):
    output = tmp_path / "report.json"
    data = b"{}\n"
    save_once(output, data, read_existing=private_bytes)
    save_once(output, data, read_existing=private_bytes)
    assert private_bytes(output) == data
    output.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        save_once(output, data, read_existing=private_bytes)
    link = tmp_path / "pilot.json"
    link.symlink_to(output)
    with pytest.raises(OSError):
        private_bytes(link)
    with pytest.raises(ValueError):
        save_once(link, data, read_existing=private_bytes)
