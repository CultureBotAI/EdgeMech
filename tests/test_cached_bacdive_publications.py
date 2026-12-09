"""Cover local object integrity, DOI ambiguity and record-level release counts."""

import hashlib
import importlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return (
        importlib.import_module("find_cached_bacdive_publications_20261209"),
        importlib.import_module("bind_cached_bacdive_publications_20261209"),
    )


def test_local_integrity_and_aliases(tmp_path, modules):
    audit, _ = modules
    data = b"%PDF-1.7\nexample"
    sha = hashlib.sha256(data).hexdigest()
    obj = tmp_path / "objects/sha256" / sha[:2] / sha
    obj.parent.mkdir(parents=True)
    record = {
        "kind": "pdf",
        "object_sha256": sha,
        "size_bytes": len(data),
        "identifiers": ["doi:10.1234/X", "doi:10.1234/y"],
    }
    catalog_bytes = json.dumps(record).encode()
    record_key = hashlib.sha256(catalog_bytes).hexdigest()
    (tmp_path / "records").mkdir()
    (tmp_path / "records" / (record_key + ".json")).write_bytes(catalog_bytes)

    def state():
        return audit.matching_objects(tmp_path, {record_key: record}, {"10.1234/x"})[0]

    assert state()["state"] == "catalog_only"
    obj.write_bytes(data)
    assert state()["state"] == "verified_local_bytes"
    assert state()["doi_alias_count"] == 2
    obj.write_bytes(b"x" * len(data))
    assert state()["state"] == "object_integrity_failure"


def test_publication_join_keeps_database_article_separate(tmp_path, monkeypatch, modules):
    audit, binder = modules
    database = binder.LPSN_DATABASE_ARTICLE
    paper = "10.1234/paper"
    mentions = tmp_path / "mentions.parquet"
    pq.write_table(
        pa.table(
            {
                "normalized_doi": [database, database, paper, paper],
                "record_index": [1, 2, 1, 1],
                "occurrence_id": ["a", "b", "a", "a"],
                "pointer": ["/1/db", "/2/db", "/1/reference", "/1/bibliography"],
            }
        ),
        mentions,
    )
    monkeypatch.setattr(
        binder, "MENTIONS_SHA256", hashlib.sha256(mentions.read_bytes()).hexdigest()
    )

    def measurement(host, entries):
        path = tmp_path / (host + ".json")
        objects = [
            {
                "matching_dois": [doi],
                "doi_alias_count": aliases,
                "record_sha256": hashlib.sha256(doi.encode()).hexdigest(),
                "object_sha256": "c" * 64,
                "kind": kind,
                "state": state,
                "size_bytes": 42,
            }
            for doi, kind, aliases, state in entries
        ]
        path.write_text(
            json.dumps(
                {
                    "host": host,
                    "roster_sha256": audit.ROSTER_SHA256,
                    "selected_roster_keys": 84671,
                    "only_doi": None,
                    "objects": objects,
                }
            )
        )
        return path

    m1 = measurement(
        "m1",
        [
            (database, "pdf", 1, "verified_local_bytes"),
            (paper, "abstract", 1, "verified_local_bytes"),
        ],
    )
    m5 = measurement(
        "m5",
        [
            (paper, "pdf", 1, "verified_local_bytes"),
            (database, "pdf", 1, "catalog_only"),
            ("10.1234/ambiguous", "fulltext", 2, "verified_local_bytes"),
        ],
    )
    m1_digest = hashlib.sha256(m1.read_bytes()).hexdigest()
    m5_digest = hashlib.sha256(m5.read_bytes()).hexdigest()
    result = binder.build(m1, m5, mentions, m1_digest, m5_digest)
    assert result["distinct_dois"] == 2 and result["dois_on_both_hosts"] == 1
    assert result["raw_mentions"] == 4 and result["distinct_record_level_witnesses"] == 2
    assert result["other_doi_mentions"] == 2 and result["other_doi_distinct_raw_records"] == 1
    assert {row["pointer"] for row in result["other_doi_locators"]} == {
        "/1/reference",
        "/1/bibliography",
    }
    assert result["scientific_credit"] == result["production_credit"] == 0
    replaced = json.loads(m1.read_bytes())
    replaced["objects"][0]["object_sha256"] = "d" * 64
    m1.write_text(json.dumps(replaced))
    with pytest.raises(ValueError, match="measurement digest"):
        binder.build(m1, m5, mentions, m1_digest, m5_digest)
    for invalid in ({"size_bytes": -1}, {"size_bytes": True}, {"object_sha256": "not-a-digest"}):
        broken = json.loads(m1.read_bytes())
        broken["objects"][0].update(invalid)
        encoded = json.dumps(broken).encode()
        m1.write_bytes(encoded)
        with pytest.raises(ValueError, match="Invalid verified object descriptor"):
            binder.build(m1, m5, mentions, hashlib.sha256(encoded).hexdigest(), m5_digest)
        m1.write_text(json.dumps(replaced))
