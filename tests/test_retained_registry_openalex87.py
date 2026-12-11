"""Only a registry record's own identifier qualifies as an exact retained work."""

import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from find_retained_registry_openalex87_20261211 import compare, records
from verify_bacdive_med_completeness_20261210 import digest


def test_archive_reference_doi_is_a_mention_only(tmp_path):
    raw = json.dumps(
        {
            "status": "ok",
            "message-type": "work",
            "message": {
                "DOI": "10.9999/source",
                "type": "journal-article",
                "reference": [{"DOI": "10.9999/candidate"}],
            },
        }
    ).encode()
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        archive.writestr("responses/test.json", raw)
    data = buf.getvalue()
    (tmp_path / "records.zip").write_bytes(data)
    result = compare(tmp_path, {"records.zip": digest(data)}, {"10.9999/candidate"})
    assert result["hits"] == []
    (mention,) = result["literal_mentions"]
    assert mention["source_response_sha256"] == digest(raw)
    assert mention["member"] == "responses/test.json"


def test_data_and_handle_roles_are_distinct():
    identifier = "10.9999/example"
    item = {
        "id": identifier,
        "type": "dois",
        "attributes": {
            "doi": identifier,
            "types": {"resourceTypeGeneral": "Dataset"},
            "relatedIdentifiers": [
                {"relationType": "IsVersionOf", "relatedIdentifier": "10.9999/parent"}
            ],
        },
    }
    doi, values = next(records({"data": [item]}))
    assert doi == identifier and values[0] == "DataCite" and values[2] is None
    assert values[4][0]["relationType"] == "IsVersionOf"
    assert list(records({"handle": identifier, "responseCode": 100})) == []
    item["id"] = "10.9999/different"
    with pytest.raises(ValueError, match="Conflicting"):
        list(records({"data": item}))


@pytest.mark.parametrize("status", [True, 1.0])
def test_handle_success_requires_an_integer(status):
    assert list(records({"handle": "10.9999/example", "responseCode": status, "values": []})) == []
