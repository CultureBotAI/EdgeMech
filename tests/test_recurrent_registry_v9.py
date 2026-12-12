import io
import json
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_recurrent_registry_to_v9_20261212 import checked_pilot, current_slots  # noqa: E402
from unresolved_crossref_comparison_sources_20261212 import registry  # noqa: E402


def test_v9_excludes_the_assigned_position_and_checks_its_original_owner():
    items = {"6508070": [{"item_pointer": "/1/External links/literature/0"}],
             "25": [{"item_pointer": "/2/External links/literature/0"}]}
    rows = [{"pmid": uid, **p, "v8_confirmed_doi": "",
             "v9_confirmed_doi": "10.1000/one" if uid == "6508070" else "",
             "annales_registered_doi": "10.1000/ONE" if uid == "6508070" else ""}
            for uid, positions in items.items() for p in positions]
    assert current_slots(items, rows) == {"25": items["25"]}
    with pytest.raises(ValueError):
        current_slots(items, [dict(rows[0], pmid="25"), rows[1]])
    with pytest.raises(ValueError):
        current_slots(items, rows[1:])


def test_source_page_positions_follow_verified_owner_specific_counts():
    doc = {"message": {"items": [{"DOI": "10.1000/a"}]}}
    member = "responses/25.json"
    raw = json.dumps(doc).encode()
    page = {"requested_pmid": "25", "member": member,
            "sha256": sha256(raw).hexdigest(), "size_bytes": len(raw)}
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr(member, raw)
        z.writestr("manifest.json", json.dumps({"pages": [page]}))
    data = buf.getvalue()
    works, owners = registry(data, expected_dois=1, expected_targets=1, page_lengths={"25": 1})
    assert owners == {"25"} and works["10.1000/a"]["positions"][0]["json_pointer"] == "/message/items/0"
    for invalid in ({"25": 5}, {"26": 1}, {"25": True}, {"25": 1, "26": 0}):
        with pytest.raises(ValueError):
            registry(data, expected_dois=1, expected_targets=1, page_lengths=invalid)


def test_saved_controls_require_identical_replay():
    checked_pilot(b'{"controls":1}', b'{"controls":1}')
    with pytest.raises(ValueError):
        checked_pilot(b'{"controls":true}', b'{"controls":1}')

