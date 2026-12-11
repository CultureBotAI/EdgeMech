"""Check bibliographic filename-count semantics and native source-role validation."""

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from summarize_compendium_reference_paths_20261211 import (  # noqa: E402
    PILOT_SHA,
    TITLES,
    observe,
    run,
    summarize,
)


def reference(url=None, role="reference"):
    title = sorted(TITLES)[0]
    index = {"role": role, "title": title, "incidental_doi_keys": [], "incidental_pmids": [],
             "explicit_url_on_item": url is not None, "native_ref_id": 11}
    item = {"title": title, "@id": 11, "authors": "Author, J."}
    if url:
        item["doi/url"] = url
    return observe(item, index)


def test_distinct_routes_and_reused_filename_remain_separate():
    urls = ["https://cdn.dsmz.de/set/sample.pdf", "http://www.dsmz.de/other/set/sample.pdf"]
    result = summarize([reference(urls[0]), reference(urls[1]), reference(urls[1]), reference()])
    assert (result["with_url"], result["without_url"], result["distinct_urls"]) == (3, 1, 2)
    assert (result["distinct_paths"], result["distinct_literal_filenames"]) == (2, 1)
    assert result["literal_filenames_on_multiple_hosts"] == 1
    assert result["hosts"]["www.dsmz.de"]["items"] == 2
    assert result["bibliographic_value_counts"]["authors"] == {"Author, J.": 4}
    assert "sample.pdf" not in str(result)


def test_bibliography_cannot_supply_a_numbered_citation():
    with pytest.raises(ValueError, match="identity"):
        reference(role="bibliography")


def test_unrelated_pilot_rejected_before_any_population_input(tmp_path):
    raw = b"{}\n"
    (tmp_path / "pilot.json").write_bytes(raw)
    args = SimpleNamespace(phase="full", out=tmp_path, index=tmp_path / "missing-index",
                           raw=tmp_path / "missing-array", pilot_sha=hashlib.sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="Unexpected saved pilot digest"):
        run(args)
    args.pilot_sha = PILOT_SHA
    with pytest.raises(ValueError, match=r"SHA-256 for pilot\.json"):
        run(args)
