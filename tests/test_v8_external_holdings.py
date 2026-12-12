"""Check v8 source-specific PMID selection, literal overlaps and ambiguous IDs."""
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
