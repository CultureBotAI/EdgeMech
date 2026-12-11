"""Check JaLC metadata identity, source type and strict positive-control fields (#321, 2026-12-11)."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from jalc_candidate_article_roles_20261211 import (  # noqa: E402
    SOURCE_RECORD,
    object_role,
    verify_registration,
)
from plan_five_jalc_identities_20261211 import CONTROL, canonical_url  # noqa: E402
from replay_five_jalc_registrations_20261211 import read  # noqa: E402


def fixture(path, replace):
    data = {"doi": CONTROL, "ra": "JaLC", "title_list": [{"title": "Metadata sample"}], "content_type": "JA",
            "creator_list": [{"names": [{"last_name": "Reader"}]}], "publisher_list": [{"publisher_name": "Repository"}]}
    data.update(replace)
    url = canonical_url(CONTROL)
    body = json.dumps({"apiType": "doi", "status": "OK", "data": data}).encode()
    (path / "responses").mkdir()
    (path / "responses/0.json").write_bytes(body)
    for field in ("started", "ended"):
        (path / f"{field}-0.utc").write_text("2026-12-11T21:44:00Z")
    (path / "transfer-0.json").write_text(json.dumps({"method": "GET", "url": url, "url_effective": url, "http_code": 200,
                                                     "size_download": len(body), "exitcode": 0, "num_redirects": 0,
                                                     "content_type": "application/json"}))
    return {"doi": CONTROL, "number": 0, "url": url}


@pytest.mark.parametrize("change", [{"doi": "10.1234/mismatch"}, {"ra": "other"}, {"title_list": [{}]},
                                    {"creator_list": [{"names": [{}]}]}, {"publisher_list": []}])
def test_rejects_inadequate_control(tmp_path, change):
    work = fixture(tmp_path, change)
    with pytest.raises(ValueError):
        read(tmp_path, work)


def test_positive_and_distinct_native_types(tmp_path):
    result, _ = read(tmp_path, fixture(tmp_path, {}))
    assert result["state"] == "registration_with_title"
    assert object_role({"content_type": "BK", "book_classification": "03"}) == "distinct_degree_thesis_with_matching_title"
    assert object_role({"content_type": "JA", "article_type": "pub", "edition": {"variation": "VoR"}}) == "indexed_article_version_of_record"
    with pytest.raises(ValueError):
        object_role({"content_type": "BK", "book_classification": 3})


@pytest.mark.parametrize(("updates", "exit_bytes"), [
    ({"object_sha256": "0" * 64}, b"2\n"), ({"record_sha256": "0" * 64}, b"2\n"),
    ({"status": "failed"}, b"2\n"), ({"size_bytes": 4.0}, b"2\n"), ({}, b"1\n"),
])
def test_registration_for_a_different_outcome_rejects(updates, exit_bytes):
    data = b"test"
    receipt = {"size_bytes": len(data), "object_sha256": hashlib.sha256(data).hexdigest(),
               "record_sha256": SOURCE_RECORD, "reason": "deferred", "status": "pending"}
    verify_registration(json.dumps(receipt).encode(), b"2\n", data)
    receipt.update(updates)
    with pytest.raises(ValueError, match="deferred JaLC"):
        verify_registration(json.dumps(receipt).encode(), exit_bytes, data)

