"""Check that the documented StrainInfo identifier scheme is the only automatic resource typing."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("qualify_bacdive_doi_resource_types_20261209")


def test_exact_normalized_identifier_scheme_and_unclassified_remainder(audit):
    keys = {
        audit.CONTROL,
        "10.60712/si-id2.17",
        "10.60712/other93.1",
        "10.60712/si-id49303",
        "10.60712/si-id49303.1.extra",
        "10.60712/si-id49303.1a",
        "10.60712/si-id４.1",
        "10.1234/si-id49303.1",
        "10.1093/database/baaf059",
    }
    result = audit.describe(keys)
    assert result["straininfo_dataset_keys"] == 2
    assert result["resource_type_unclassified_by_this_rule"] == 7
    assert result["all_keys_plain_sha256"] == audit.digest(audit.line_bytes(keys))
    assert result["straininfo_dataset_keys_plain_sha256"] == audit.digest(
        audit.line_bytes({audit.CONTROL, "10.60712/si-id2.17"})
    )
    assert audit.describe(set())["typed_reference_or_bibliography_keys"] == 0


def test_control_requires_dataset_type_and_entity_identity(audit):
    source = {
        "doi": audit.CONTROL,
        "types": {"resourceTypeGeneral": "Dataset"},
        "titles": [{"title": "StrainInfo SI-ID 49303.1"}],
        "url": "https://straininfo.dsmz.de/strain/49303",
    }
    audit.verify_control({"data": {"attributes": source}})
    for key, value in [
        ("doi", "10.60712/si-id22.1"),
        ("types", {"resourceTypeGeneral": "Text"}),
        ("titles", [{"title": "Unrelated"}]),
        ("url", "https://example.org/"),
    ]:
        with pytest.raises(ValueError, match="DataCite control"):
            audit.verify_control({"data": {"attributes": {**source, key: value}}})
