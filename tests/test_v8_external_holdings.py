"""Check v8 source-specific PMID selection, literal overlaps and ambiguous IDs."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_v8_external_holdings_20261211 as audit  # noqa: E402


def test_numbered_title_uses_its_own_pmid():
    row = {"doi": "10.1/example", "v8_source_routes": "literal+numbered_title",
           "external_pmid": "", "numbered_title_attributed_pmid": "42"}
    assert audit.external_work(row) == {"doi": "10.1/example", "pmid": "42",
                                        "route": "numbered_title", "literal_overlap": True}
    assert audit.external_work({"v8_source_routes": "literal"}) is None


def test_wrong_route_or_unclear_identifier_is_refused():
    with pytest.raises(ValueError, match="Unexpected external route"):
        audit.external_work({"v8_source_routes": "unassigned"})
    with pytest.raises(ValueError, match="Missing single external PMID"):
        audit.external_work({"v8_source_routes": "pmid_only_item", "external_pmid": "42|43"})


def test_catalog_entry_with_removed_identifier_fails_authentication():
    raw = '{"identifiers":["pmid:42"],"title":"Méthodes"}\n'.encode()
    pin = audit.sha(raw)
    entry = json.loads(raw)
    assert audit.authenticated_index({pin: entry})["pmid:42"] == {pin}
    entry["identifiers"] = []
    with pytest.raises(ValueError, match="canonical key differ"):
        audit.authenticated_index({pin: entry})


@pytest.mark.parametrize("count", [0.0, False])
def test_catalog_count_requires_an_integer(tmp_path, count):
    stamp = "2026-12-11T23:00:00Z"
    for name in ("started.utc", "finished.utc"):
        (tmp_path / name).write_text(stamp)
    (tmp_path / "catalog.json").write_text("{}")
    (tmp_path / "status.json").write_text(json.dumps({"status": "ok", "network_used": False, "catalog_records": count}))
    with pytest.raises(ValueError, match="Incomplete offline catalog snapshot"):
        audit.report("positive", None, tmp_path)
