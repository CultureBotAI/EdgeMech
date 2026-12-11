import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import join_rhea_product_citations_20261211 as join  # noqa: E402


def row(i, subject):
    return dict(ordinal=i, occurrence_id=f"occ-{i}", row_sha256=str(i), subject=subject, relation="RO:0002234")


def test_occurrence_and_candidate_multiplicity():
    catalog, counts = join.med_pairs([
        dict(raw_pmid="7", raw_doi="a", indexed_doi="a", status="DOI_MATCH"),
        dict(raw_pmid="8", raw_doi="b", indexed_doi="b", status="DOI_MATCH"),
        dict(raw_pmid="8", raw_doi="c", indexed_doi="b", status="DOI_DIFFERS"),
        dict(raw_pmid="9", raw_doi="d", status="PMID_NOT_RETURNED"),
    ])
    root = "http://rdf.ncbi.nlm.nih.gov/pubmed/"
    rows = [row(1, "A"), row(2, "A"), row(3, "B"), row(4, "C"), row(5, "D")]
    native = {"A": [root + "7", root + "8"], "B": [root + "9", root + "6"], "C": [], "D": ["opaque"]}
    report = join.report(rows, native, catalog, "pin", counts)
    assert report["reactions"]["A"]["same_item_exact_dois"] == ["a", "b"]
    assert report["native_pmid_evidence"]["6"]["pair_status"] == "no_bacdive_same_item_pair"
    assert len(report["native_pmid_evidence"]["8"]["observed_pairs"]) == 2
    roles = report["summary"]["roles"]
    assert roles["exact_bacdive_work"] == roles["doi_differs"] == {"reactions": 1, "originals": 2}
    assert roles["no_native_citation"] == roles["pmid_not_returned"] == {"reactions": 1, "originals": 1}
    assert roles["pmid_absent_from_same_item_pairs"] == roles["other_native_citation"] == roles["no_native_citation"]
    assert report["reactions"]["D"]["other_citation_values"] == ["opaque"]


def test_status_is_not_promoted():
    with pytest.raises(ValueError, match="Exact MED DOI differs"):
        join.med_pairs([dict(raw_pmid="7", raw_doi="a", indexed_doi="b", status="DOI_MATCH")])
    with pytest.raises(ValueError, match="Directed reaction missing"):
        join.report([row(1, "A")], {}, {}, "pin", {})
    with pytest.raises(ValueError, match="Duplicate physical"):
        join.report([row(1, "A"), row(1, "A")], {"A": []}, {}, "pin", {})


def test_full_rejects_wrong_saved_pilot_before_expansion(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(b"wrong")
    pilot.chmod(0o600)
    example = row(join.OUTPUT.pilot, "sample-reaction")
    example["row_sha256"] = join.OUTPUT.pilot_sha
    inputs = {
        "med": gzip.compress(b'{"pairs":[],"counts_by_pair":{}}'),
        "one": json.dumps({"rows": [example]}).encode(),
        "control": b'{"rhea":"sample-reaction","rows":[]}',
    }
    monkeypatch.setattr(join.core, "pinned", lambda path, _expected: inputs[path])
    calls = []

    def native(_args, subject=None):
        calls.append(subject)
        return {"sample-reaction": []}

    monkeypatch.setattr(join, "native_links", native)
    args = SimpleNamespace(med="med", one="one", citation_control="control", verified_pilot=pilot, all="unopened")
    with pytest.raises(ValueError, match="Output bytes differ"):
        join.run(args)
    assert calls == ["sample-reaction"]
