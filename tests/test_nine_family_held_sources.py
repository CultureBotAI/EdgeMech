"""Keep literal field ownership and measured library/body status independent."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_nine_family_held_sources_20261211 import (  # noqa: E402
    ROSTER,
    check_m1_record,
    held_by_doi,
    select,
)


def test_only_measured_bodies_and_direct_family_sources(tmp_path):
    report = {
        "host": "m5",
        "only_doi": None,
        "roster_sha256": ROSTER,
        "selected_roster_keys": 84671,
    }
    body = {
        "matching_dois": ["direct", "ambiguous", "authored"],
        "kind": "pdf",
        "state": "verified_local_bytes",
        "object_sha256": "d" * 64,
        "record_sha256": "2" * 64,
        "size_bytes": 10,
    }
    report["objects"] = [
        body,
        dict(body, matching_dois=["abstract"], kind="abstract"),
        dict(body, matching_dois=["catalog"], state="catalog_only"),
    ]
    holdings = {"m1": {}, "m5": held_by_doi(report, "m5")}
    keys = {
        k: {"shape": {"direct_or_single": 1}} for k in ("direct", "authored", "abstract", "catalog")
    }
    keys["ambiguous"] = {"shape": {"any_possible": 2}}
    found = select(keys, {"authored"}, holdings, tmp_path)
    assert set(found) == {"direct"}
    assert found["direct"]["verified_body_records"] == {"m1": [], "m5": [body]}


def test_local_reopen_checks_identity_and_complete_payload(tmp_path):
    payload = b"complete body"
    sha = hashlib.sha256(payload).hexdigest()
    store = tmp_path / "objects" / "sha256" / sha[:2]
    store.mkdir(parents=True)
    (store / sha).write_bytes(payload)
    record = {
        "identifiers": ["doi:10.10/example"],
        "object_sha256": sha,
        "size_bytes": len(payload),
        "kind": "pdf",
    }
    raw = json.dumps(record).encode()
    identity = hashlib.sha256(raw).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / f"{identity}.json").write_bytes(raw)
    observation = {**record, "record_sha256": identity}
    check_m1_record(tmp_path, "10.10/example", observation)
    with pytest.raises(ValueError):
        check_m1_record(tmp_path, "10.10/different", observation)
    (store / sha).write_bytes(payload[:-1])
    with pytest.raises(ValueError):
        check_m1_record(tmp_path, "10.10/example", observation)
