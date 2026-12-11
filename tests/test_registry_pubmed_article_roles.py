"""Synthetic DOI registry role, date, venue and article-coordinate checks."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_registry_article_roles_20261211 import disposition, registration_evidence  # noqa: E402


def sample():
    native = {"title": "Example title.", "pubdate": "1987 Mar", "issn": "1234-5678", "essn": "",
              "fulljournalname": "Journal name", "volume": "9", "issue": "2", "pages": "150-7"}
    registry = {"type": "journal-article", "title": ["Example title"], "ISSN": ["1234-5678"],
                "volume": "9", "issue": "2", "page": "150–157", "issued": {"date-parts": [[1987, 3]]},
                "container-title": ["Journal name"], "relation": {}}
    return native, registry


def test_journal_article_requires_competing_edition_checks():
    native, registry = sample()
    assert disposition(registration_evidence(native, registry))[0] == "primary_article_verified"
    registry["relation"] = {"has-preprint": [{"id": "demo"}]}
    assert disposition(registration_evidence(native, registry))[0] == "primary_article_verified"
    registry["relation"] = {"is-preprint-of": [{"id": "demo"}]}
    assert disposition(registration_evidence(native, registry))[0] == "alternate_version_or_deposit"
    registry["title"] = ["Different article"]
    assert disposition(registration_evidence(native, registry))[0] == "registry_record_role_unconfirmed"


@pytest.mark.parametrize(("key", "value", "status"), [
    ("page", "151–157", "unresolved_bibliographic_discrepancy"),
    ("type", "posted-content", "registry_record_role_unconfirmed"),
    ("title", ["Another title"], "unresolved_bibliographic_discrepancy"),
    ("issued", {"date-parts": [[1988]]}, "unresolved_bibliographic_discrepancy"),
])
def test_do_not_confirm_conflicts_or_alternate_types(key, value, status):
    native, registry = sample()
    registry[key] = value
    assert disposition(registration_evidence(native, registry))[0] == status


def test_matching_journal_name_preserves_disjoint_supplied_serials():
    native, registry = sample()
    registry["ISSN"] = ["9999-8888"]
    evidence = registration_evidence(native, registry)
    assert evidence["fields"]["venue"] == "agree"
    assert evidence["fields"]["issn"] == "differ"
    assert disposition(evidence)[0] == "unresolved_bibliographic_discrepancy"


def test_original_title_alone_does_not_confirm_registry_edition():
    native, registry = sample()
    registry.update(title=["Separate edition"], **{"original-title": [native["title"]]})
    evidence = registration_evidence(native, registry)
    assert evidence["fields"]["original_title"] == "agree"
    assert evidence["fields"]["title"] == "differ"
    assert disposition(evidence)[0] == "unresolved_bibliographic_discrepancy"
