"""Reject cross-query, partial and overbroad DataCite responses on synthetic identifiers."""

import importlib
import json
from pathlib import Path
from urllib.parse import urlencode

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("check_straininfo_datacite_registration_20261210")


def source(audit, keys):
    return {
        "data": [
            {
                "id": k,
                "type": "dois",
                "attributes": {
                    "doi": k,
                    "types": {"resourceTypeGeneral": "Dataset"},
                    "url": f"https://straininfo.dsmz.de/strain/{audit.REGEX.fullmatch(k)[1]}",
                },
            }
            for k in keys
        ],
        "links": {"self": audit.ENDPOINT + "?" + urlencode(audit.request_params(keys))},
        "meta": {"total": len(keys), "page": 1, "totalPages": 1},
    }


def test_separate_type_url_and_absence(audit):
    keys = ["10.60712/si-id93.7", "10.60712/si-id32.3", "10.60712/si-id9.1"]
    page = source(audit, keys)
    page["data"].pop()
    page["meta"]["total"] = 2
    page["data"][1]["attributes"].update(
        types={"resourceTypeGeneral": "Text"}, url="https://example.org"
    )
    observed = audit.verify(json.dumps(page), keys)
    assert observed[keys[0]]["landing_id_matches"]
    assert observed[keys[0]]["resource_type_general"] == "Dataset"
    assert observed[keys[1]]["resource_type_general"] == "Text"
    assert not observed[keys[1]]["landing_id_matches"]
    assert observed[keys[2]] is None


@pytest.mark.parametrize(
    "defect", ["scope", "duplicate", "extra-field", "partial", "boolean", "extra-key"]
)
def test_source_boundaries(audit, defect):
    keys = ["10.60712/si-id93.1", "10.60712/si-id108.1"]
    page = source(audit, keys)
    if defect == "scope":
        page["links"]["self"] = source(audit, keys[:1])["links"]["self"]
    elif defect == "duplicate":
        page["data"][1] = page["data"][0]
    elif defect == "extra-field":
        page["data"][0]["attributes"]["titles"] = []
    elif defect == "partial":
        page["links"]["next"] = "https://api.datacite.org/dois"
    elif defect == "boolean":
        page["meta"]["page"] = True
    elif defect == "extra-key":
        page["data"][0]["id"] = page["data"][0]["attributes"]["doi"] = "10.60712/si-id93.2"
    with pytest.raises(ValueError):
        audit.verify(json.dumps(page), keys)
