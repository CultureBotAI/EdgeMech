"""Registry identity, source boundaries and holdings for the private portable export."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_jalc_datacite_attributions_20261211 import (  # noqa: E402
    BASE,
    PRIMARY,
    REVIEWED_ROLE_TABLES,
    THESIS,
    registration,
    reviewed_roles,
    work_row,
)


def example(agency, data, **role):
    payload = json.dumps({"data": data, "status": "OK"}).encode()
    sha = hashlib.sha256(payload).hexdigest()
    common = {"pmid": "12", "doi": "10.1000/example", "pubmed_pointer": "/result/12"}
    role = {**common, "reason": "Same coordinates", **role}
    source = {**common, "path": "r.json", "bytes": len(payload), "sha256": sha, "http_status": 200,
              "pubmed": {"uid": "12"}, "pubmed_member": "p.json", "pubmed_sha256": "a" * 64}
    if agency == "jalc":
        role.update(source_member="r.json", source_sha256=sha, pubmed_response_member="p.json",
                    pubmed_response_sha256="a" * 64, edition=data["edition"], content_type=data["content_type"])
    else:
        source["attributes"] = data["attributes"]
        role.update(datacite_source_member="r.json", datacite_source_sha256=sha,
                    pubmed_source_member="p.json", pubmed_source_sha256="a" * 64)
    return role, source, payload


@pytest.mark.parametrize("version, admitted", [("VoR", True), ("AM", False)])
def test_authenticate_primary_edition(version, admitted):
    data = {"doi": "10.1000/Example", "ra": "JaLC", "content_type": "JA",
            "edition": {"variation": version}, "article_type": "pub"}
    args = example("jalc", data, role=PRIMARY, article_type="pub")
    if admitted:
        assert registration("jalc", *args)[1:5] == ["10.1000/Example", PRIMARY, "same_indexed_article", "verified"]
    else:
        with pytest.raises(ValueError):
            registration("jalc", *args)


def test_thesis_with_matching_title_remains_distinct():
    data = {"doi": "10.1000/Example", "ra": "JaLC", "content_type": "BK",
            "edition": {"format": "image/jp2"}, "book_classification": "03"}
    args = example("jalc", data, role=THESIS, book_classification="03")
    assert registration("jalc", *args)[2:5] == [THESIS, "distinct_degree_thesis", "distinct_object"]


def test_repository_article_type_and_same_work_do_not_establish_primary():
    data = {"type": "dois", "id": "10.1000/Example",
            "attributes": {"doi": "10.1000/Example", "types": {"resourceTypeGeneral": "JournalArticle"}}}
    role, source, payload = example("datacite", data, work_identity="same_indexed_article",
                                    registered_object_role="repository_item", primary_edition_doi="unestablished")
    assert registration("datacite", role, source, payload)[2:5] == ["repository_item", "same_indexed_article", "unestablished"]
    source["pubmed"]["uid"] = "21"
    with pytest.raises(ValueError):
        registration("datacite", role, source, payload)


def test_new_key_distinguishes_measured_catalogue_absence_and_unknown_remote():
    row = work_row("10.1000/new", None, "12", 1, set())
    assert row[BASE.index("m1_held")] == "0" and row[BASE.index("m5_held")] == "NA"
    with pytest.raises(ValueError):
        work_row("10.1000/new", None, "12", 1, {"pmid:12"})


def test_swapped_repository_roles_require_a_new_review(monkeypatch):
    decisions = [{"doi": "10.1000/a", "registered_object_role": "dortmund_repository_journal_article"},
                 {"doi": "10.1000/b", "registered_object_role": "figshare_repository_journal_contribution"}]
    original = json.dumps(decisions).encode()
    monkeypatch.setitem(REVIEWED_ROLE_TABLES, "datacite", hashlib.sha256(original).hexdigest())
    assert reviewed_roles("datacite", original) == decisions
    decisions[1]["registered_object_role"] = decisions[0]["registered_object_role"]
    with pytest.raises(ValueError, match="reviewed registry role table"):
        reviewed_roles("datacite", json.dumps(decisions).encode())
