import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("verify_zero_link_med_abstracts_20261212")


def source(audit, root, items):
    content = json.dumps(
        {"request": {"resultType": "core"}, "resultList": {"result": items}}
    ).encode()
    pin = audit.digest(content)
    (root / "page.json").write_bytes(content)
    manifest = root / "CORE.sha256"
    manifest.write_text(f"{pin}  page.json\n")
    return pin, audit.source_reader(root, [(manifest.name, audit.digest(manifest.read_bytes()))])


def item(pmid="42", abstract="<p>Known text.</p>"):
    return {"source": "MED", "id": pmid, "pmid": pmid, "doi": "10.1234/X", "abstractText": abstract}


def pair(pmid, pins, abstract):
    return {
        "pmid": pmid,
        "core_response_sha256": pins,
        "abstract_sha256": abstract,
        "status": "EXACT_ABSTRACT" if abstract else "EXACT_NO_ABSTRACT",
    }


def holding(doi):
    return {"doi": doi, "release_originals": "12", "m1_verified_body": "0", "m5_verified_body": "0"}


def test_raw_proof_and_missing_statuses(audit, tmp_path):
    pin, load = source(audit, tmp_path, [item(), item("43", "<p> </p>")])
    abstract = audit.digest(item()["abstractText"].encode())
    index = {
        "10.1234/x": {"pairs": [pair("42", ["0" * 64, pin], abstract), pair("43", [pin], None)]},
        "10.1234/y": {
            "pairs": [
                {
                    "pmid": "10",
                    "status": "HELD_ABSTRACT_CORE_UNMEASURED",
                    "abstract_sha256": None,
                    "core_response_sha256": [],
                }
            ]
        },
    }
    rows = audit.project([holding("10.1234/" + suffix) for suffix in "xyz"], index, load)
    assert [(r["raw_med_status"], r["release_originals"]) for r in rows] == [
        ("verified_abstract", "12"),
        ("indexed_core_unmeasured", "12"),
        ("doi_absent_from_med_index", "12"),
    ]
    assert rows[0]["verified_abstract_pmids"] == "42"
    first, second = rows[0]["pair_evidence"]
    unlisted, witness = first["responses"]
    assert unlisted["status"] == "page_outside_manifests"
    assert witness["pointer"] == "/resultList/result/0"
    assert witness["abstract_characters"] == len(item()["abstractText"])
    assert second["status"] == "verified_no_abstract"
    assert "Known text." not in json.dumps(rows)


@pytest.mark.parametrize("change", ["doi", "source", "id", "pmid", "abstract", "duplicate", "page"])
def test_reject_changed_or_ambiguous_source(audit, tmp_path, change):
    record = item()
    if change in record:
        record[change] = "unrelated"
    if change == "abstract":
        record["abstractText"] = "Different"
    pin, load = source(audit, tmp_path, [record, record] if change == "duplicate" else [record])
    if change == "page":
        (tmp_path / "page.json").write_bytes(b"modified")
    with pytest.raises(
        ValueError, match="SHA-256 mismatch|exactly one raw MED|Raw abstract differs"
    ):
        audit.verify_pair(
            "10.1234/x", pair("42", [pin], audit.digest(item()["abstractText"].encode())), load
        )


def test_missing_listed_page_and_repeated_populations(audit, tmp_path):
    pin, load = source(audit, tmp_path, [item()])
    (tmp_path / "page.json").unlink()
    enrolled = pair("42", [pin], audit.digest(item()["abstractText"].encode()))
    result = audit.verify_pair("10.1234/x", enrolled, load)
    assert result["status"] == "unverified_page"
    assert result["responses"][0]["status"] == "listed_page_missing"
    with pytest.raises(ValueError, match="duplicate indexed PMID"):
        audit.project([holding("10.1234/x")], {"10.1234/x": {"pairs": [enrolled, enrolled]}}, load)
    with pytest.raises(ValueError, match="duplicate holdings DOI"):
        audit.project([holding("10.1234/x")] * 2, {}, load)
