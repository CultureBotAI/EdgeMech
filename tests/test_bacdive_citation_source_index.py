"""Exercise repeated raw citations, source exceptions and persisted pilot checks."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import index_bacdive_citation_sources_20261210 as index  # noqa: E402


def test_two_pmids_and_two_hosts_do_not_multiply_raw_mentions():
    doi = index.PILOT
    roles = {doi: {"bibliography": 2}}
    med = {doi: {"pairs": [{"pmid": "34875839", "status": "EXACT_ABSTRACT"},
                            {"pmid": "35114794", "status": "EXACT_NO_ABSTRACT"}]}}
    library = {doi: [{"host": "m5", "record_sha256": "record1", "state": "catalog_only", "kind": "pdf"},
                     {"host": "m1", "record_sha256": "record2", "state": "verified_local_bytes", "kind": "abstract"}]}
    result = index.report([doi], {}, {}, roles, {}, med, {}, library)
    row = result["rows"][doi]
    assert row["pairs"] == med[doi]["pairs"]
    assert row["text_evidence"] == ["EXACT_ABSTRACT", "local_abstract"]
    assert result["by_group"]["historical_med_match"] == {
        "keys": 1, "mentions": 2, "keys_with_text_evidence": 1,
        "keys_with_verified_literal_body": 0, "keys_with_verified_work_body": 0}


def test_corrected_work_keeps_raw_key_and_unresolved_text_status():
    raw, work = "10.0000/as-printed", "10.0000/registered"
    evidence = {raw: {"literal": raw, "work": work, "group": "no_same_item_pmid",
                      "access_status": "candidate_abstract_identity_unresolved"}}
    result = index.citation(raw, {raw: {"bibliography": 1}}, {}, {}, evidence, {})
    assert result["exception"]["work"] == work and result["text_evidence"] == []


def test_library_record_bound_to_a_corrected_work():
    raw, work = "10.0000/as-printed", "10.0000/corrected"
    exception = {raw: {"literal": raw, "work": work, "group": "no_same_item_pmid", "access_status": "prior_text"}}
    record = {"host": "m5", "record_sha256": "record", "state": "verified_local_bytes", "kind": "pdf"}
    result = index.report([raw], {}, {}, {raw: {"bibliography": 1}}, {}, {}, exception, {work: [record]})
    stats = result["by_group"]["no_same_item_pmid"]
    assert stats["keys_with_verified_literal_body"] == 0 and stats["keys_with_verified_work_body"] == 1
    assert result["rows"][raw]["library"] == [{**record, "matched_dois": [work]}]
    assert index.matched_holdings(raw, work, {raw: [record], work: [record]}) == [
        {**record, "matched_dois": [raw, work]}]


def test_full_run_requires_exact_private_pilot(tmp_path):
    pilot = tmp_path / "pilot.gz"
    pilot.write_bytes(b"original")
    pilot.chmod(0o600)
    index.confirm_saved_pilot(pilot, b"original")
    with pytest.raises(ValueError, match="bytes differ"):
        index.confirm_saved_pilot(pilot, b"changed")
    pilot.chmod(0o644)
    with pytest.raises(ValueError, match="private pilot"):
        index.confirm_saved_pilot(pilot, b"original")
