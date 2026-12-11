"""Test the work-level scope of the offline PMID audit."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_retained_openalex_pmids_20261211 import eligible_path, identity_rows  # noqa: E402


def test_only_a_work_own_pmid_is_attached():
    work = {"id": "https://openalex.org/W1", "doi": "https://doi.org/10.1234/TEST",
            "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/99/"},
            "cited": {"ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/88"}}}
    sibling = {"id": "https://openalex.org/W2", "cited": work}
    page = json.dumps({"results": [work, sibling]})
    assert identity_rows(page) == [("W1", "99", ("10.1234/test",)), ("W2", "", ())]


def test_response_envelope_authenticates_body_before_reading():
    body = json.dumps({"id": "https://openalex.org/W3"})
    envelope = {"request": "https://api.openalex.org/works/W3", "status": 200,
                "body_utf8": body, "body_sha256": hashlib.sha256(body.encode()).hexdigest()}
    assert identity_rows(json.dumps(envelope)) == [("W3", "", ())]
    envelope["body_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest differs"):
        identity_rows(json.dumps(envelope))


def test_predeclared_path_must_stay_in_older_sources(tmp_path):
    current = tmp_path / "unresolved-1083-openalex-identity-20261211"
    current.mkdir()
    source = current / "source.json"
    source.touch()
    with pytest.raises(ValueError, match="Excluded"):
        eligible_path(tmp_path, source)
    link = tmp_path / "old.json"
    link.symlink_to(source)
    with pytest.raises(ValueError, match="Excluded"):
        eligible_path(tmp_path, link)
