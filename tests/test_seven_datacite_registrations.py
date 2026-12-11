"""Exercise exact registration identity and the positive pilot (#321, 2026-12-11)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from replay_seven_datacite_registrations_20261211 import CONTROL, read  # noqa: E402


def fixture(directory, *, number=0, returned=CONTROL, status=200, creators=True, replace=None):
    url = "https://api.datacite.org/dois/" + CONTROL
    attributes = {"doi": returned, "titles": [{"title": "Control"}], "creators": [{"name": "A"}] if creators else [],
                  "publicationYear": 2001, "publisher": "Journal", "types": {"resourceTypeGeneral": "JournalArticle"},
                  "descriptions": [{"description": "not part of projection"}]}
    attributes.update(replace or {})
    raw = json.dumps({"data": {"id": returned, "type": "dois", "attributes": attributes}}).encode()
    (directory / "responses").mkdir()
    (directory / f"responses/{number}.json").write_bytes(raw)
    for field in ("started", "ended"):
        (directory / f"{field}-{number}.utc").write_text("2026-12-11T20:00:00Z")
    transfer = {"url": url, "url_effective": url, "method": "GET", "num_redirects": 0, "http_code": status,
                "size_download": len(raw), "exitcode": 0, "content_type": "application/vnd.api+json"}
    (directory / f"transfer-{number}.json").write_text(json.dumps(transfer))
    return {"number": number, "doi": CONTROL, "url": url}


@pytest.mark.parametrize("case", ["wrong_doi", "missing_creators", "missing_control"])
def test_rejects_inadequate_control(tmp_path, case):
    work = fixture(tmp_path, returned="10.9999/other" if case == "wrong_doi" else CONTROL,
                   creators=case != "missing_creators", status=404 if case == "missing_control" else 200)
    with pytest.raises(ValueError):
        read(tmp_path, work)


def test_valid_registration_preserves_selected_bibliography(tmp_path):
    row, original = read(tmp_path, fixture(tmp_path))
    assert row["attributes"]["types"]["resourceTypeGeneral"] == "JournalArticle"
    assert "descriptions" not in row["attributes"]
    assert row["bytes"] == len(original)


@pytest.mark.parametrize("replacement", [
    {"titles": [{}], "creators": [{}], "publicationYear": True},
    {"titles": [{"title": "   "}]}, {"creators": [{"name": 5}]}, {"publicationYear": True},
    {"publisher": " "}, {"types": {"resourceTypeGeneral": []}},
])
def test_control_requires_substantive_fields(tmp_path, replacement):
    work = fixture(tmp_path, replace=replacement)
    with pytest.raises(ValueError, match="full positive"):
        read(tmp_path, work)

