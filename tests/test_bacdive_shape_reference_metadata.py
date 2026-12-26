"""Verify the keyset and URL-host association for DOI-free references (#350)."""
import importlib
import json
from pathlib import Path


def test_swapping_url_hosts_changes_the_joint_counts_even_with_equal_marginals(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    mod = importlib.import_module("summarize_bacdive_shape_reference_metadata_20261209")
    ref_links = []
    for index, ref in enumerate([1, 2]):
        entry = {"reference_pointer": f"/0/Reference/{index}", "raw_reference_id": ref,
                 "reference_id": str(ref), "doi_occurrences": []}
        ref_links.append({"resolution": "unique", "ref_pointer": f"/0/shape/refs/{index}",
                          "raw_reference_id": ref, "reference_id": str(ref), "entries": [entry]})
    row = {"raw_record_indices": [0], "occurrence_id": "one", "row_number": 42, "bacdive_id": 1, "disposition": mod.DISPOSITION,
           "matching_field_observations": [{"field_pointer": "/0/shape/value", "raw_shape": "rod",
                                            "reference_links": ref_links}]}
    lines = json.dumps(row).encode()
    (tmp_path / "occurrences.jsonl").write_bytes(lines)
    monkeypatch.setattr(mod, "OCCURRENCES", mod.digest(lines))
    summary = mod.encoded({"occurrence_jsonl_sha256": mod.OCCURRENCES, "raw_sha256": mod.RAW_SHA,
                           "release_manifest_sha256": "release", "scope_sha256": "scope",
                           "dispositions": {mod.DISPOSITION: 1}})
    (tmp_path / "summary.json").write_bytes(summary)
    monkeypatch.setattr(mod, "SUMMARY", mod.digest(summary))
    first = {"@id": 1, "catalogue": "Example", "doi/url": "https://one.example/1"}
    second = {"@id": 2, "doi/url": "https://two.example/2"}
    record = {"General": {"BacDive-ID": 1}, "shape": {"value": "rod", "refs": [1, 2]}, "Reference": [first, second]}
    monkeypatch.setattr(mod, "iter_records", lambda _: [(0, record)])
    before = mod.summarize(tmp_path, tmp_path, None)
    first["doi/url"], second["doi/url"] = second["doi/url"], first["doi/url"]
    after = mod.summarize(tmp_path, tmp_path, None)
    assert before["reference_key_sets"] == after["reference_key_sets"]
    assert before["absolute_http_urls_by_field_and_host"] == after["absolute_http_urls_by_field_and_host"]
    field = "reference_key_sets_with_url_hosts"
    assert before[field] != after[field]
    assert [(x["url_fields_and_hosts"][0]["host"], x["entries"]) for x in before[field]] == [
        ("one.example", 1), ("two.example", 1)]
    first.update(title="Notes", authors=[{"name": "Example"}], citation="PMID 12345678.")
    second.update(title="Notes", authors={"name": "Example"},
                  citation="See (https://pubmed.ncbi.nlm.nih.gov/23456789/). PMID: 34567890")
    pilot = mod.summarize(tmp_path, tmp_path, 42)
    assert pilot["distinct_literal_title_author_pairs"] == 2
    assert pilot["distinct_well_formed_pmids"] == 3
    assert pilot["occurrences_with_well_formed_pmid"] == 1
    assert not mod.metadata({"text": "PMID123 PMID: 123456789 https://other.example/123/"})[1]
