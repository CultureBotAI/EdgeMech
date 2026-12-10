"""Check that registrations bind a real source object to its query, including substitutions (#797)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import register_bacdive_reference_responses_20261210 as register  # noqa: E402


def test_reopened_canonical_record_must_name_the_enrolled_object_and_query(tmp_path):
    raw = b"source response"
    obj = register.sha(raw)
    request = register.sha(register.query_bytes(["28677"]))
    finished = "2026-12-10T20:36:23Z"
    part = {"ids": ["28677"], "response_sha256": obj, "response_bytes": len(raw),
            "request_sha256": request, "finished_utc": finished}
    key = "source:bacdive:reference-query-" + request + "-srj"
    canonical = {"object_sha256": obj, "size_bytes": len(raw), "identifiers": [key],
                 "kind": "artifact", "media_type": "application/sparql-results+json",
                 "source_url": register.ENDPOINT, "rights": "open-access", "license": "CC BY 4.0",
                 "acquired_at": finished, "provenance": register.source_provenance(part)}
    objects = tmp_path / "objects" / "sha256" / obj[:2]
    objects.mkdir(parents=True)
    (objects / obj).write_bytes(raw)
    records = tmp_path / "records"
    records.mkdir()

    def save_record(record):
        data = register.encode(record)
        digest = register.sha(data)
        (records / (digest + ".json")).write_bytes(data)
        return {"object_sha256": obj, "size_bytes": len(raw), "record_sha256": digest}

    assert register.verified_registration(save_record(canonical), part, tmp_path)["identifier"] == key
    other = save_record(canonical | {"object_sha256": "0" * 64})
    with pytest.raises(ValueError, match="does not bind"):
        register.verified_registration(other, part, tmp_path)
