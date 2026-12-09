"""Verify the independent BacDive sidecar replay and single-case mode for PR #295."""

import hashlib
import importlib
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts/adhoc"))
    return importlib.import_module("verify_bacdive_citation_sidecars_20261208")


def lpsn_case(verifier, row=None):
    row = row or {"predicate": "biolink:subclass_of", "subject": "kgmicrobe.strain:bacdive_1",
                  "object": "lpsn:123", "object_label": "Example species"}
    bid = int(row["subject"].split("_")[-1])
    name = row["object_label"]
    ref = {"@id": 7, "catalogue": "Example catalogue"}
    record = {
        "General": {"BacDive-ID": bid},
        "Name and taxonomic classification": {"@ref": 99, "LPSN": {"species": name, "@ref": 7}},
        "Reference": [ref, {"@id": 99, "catalogue": "Enclosing record reference"}],
    }
    owner = "/0/Name and taxonomic classification/LPSN"
    sidecar = {
        "occurrence": row, "manifest_sha256": verifier.TRACKED[verifier.MANIFEST],
        "raw_sha256": verifier.RAW_SHA, "disposition": "record_only", "review_status": "queued",
        "release_binding": "unresolved", "production_credit": 0,
        "reason": "Resolving the target LPSN identifier requires the versioned external crosswalk",
        "fields": [], "records": [{"pointer": "/0", "bacdive_id": bid, "doi": None,
                                   "url": f"https://bacdive.dsmz.de/strain/{bid}"}],
        "leads": [{"role": "name_resolves_text_only", "pointer": owner + "/species",
                   "value": name, "ref_owner_pointer": owner, "ref_ids": [7],
                   "refs": [{"id": 7, "pointer": "/0/Reference/0", "entry": ref.copy()}]}],
    }
    return row, record, sidecar


@pytest.mark.parametrize("tamper", [
    "scientific_rationale", "other_disposition_rationale", "name", "role", "parent_pointer",
    "ref_pointer", "missing_lead", "promoted_field", "wrong_id",
])
def test_lpsn_replay_rejects_substituted_rationale_or_lead(verifier, tamper):
    row, record, sidecar = lpsn_case(verifier)
    verifier.check_saved(row, [(0, record)], sidecar)
    altered = deepcopy(sidecar)
    if tamper == "scientific_rationale":
        altered["reason"] = "The literature confirms the graph relation"
    elif tamper == "other_disposition_rationale":
        altered["reason"] = "No matching typed NCBI identifier"
    elif tamper == "name":
        altered["leads"][0]["value"] = "Other species"
    elif tamper == "role":
        altered["leads"][0]["role"] = "numeric_lpsn_id_verified"
    elif tamper == "parent_pointer":
        altered["leads"][0]["ref_owner_pointer"] = "/0/Name and taxonomic classification"
    elif tamper == "ref_pointer":
        altered["leads"][0]["refs"][0]["pointer"] = "/0/Reference/1"
    elif tamper == "missing_lead":
        del altered["leads"]
    elif tamper == "promoted_field":
        altered["fields"] = altered["leads"]
    else:
        altered["occurrence"]["object"] = "lpsn:99"
    with pytest.raises(ValueError):
        verifier.check_saved(row, [(0, record)], altered)


@pytest.mark.parametrize("ref_field", [{}, {"@ref": None}, {"@ref": []}],
                         ids=["missing", "null", "empty-list"])
def test_parent_reference_cannot_be_inherited(verifier, ref_field):
    row, record, sidecar = lpsn_case(verifier)
    lpsn = record["Name and taxonomic classification"]["LPSN"]
    del lpsn["@ref"]
    lpsn.update(ref_field)
    lead = sidecar["leads"][0]
    lead.update(ref_ids=[], refs=[], ref_owner_pointer=None)
    verifier.check_saved(row, [(0, record)], sidecar)
    lead["ref_owner_pointer"] = "/0/Name and taxonomic classification"
    with pytest.raises(ValueError, match="LPSN name lead"):
        verifier.check_saved(row, [(0, record)], sidecar)


def test_missing_text_match_must_not_gain_a_lead(verifier):
    row, record, sidecar = lpsn_case(verifier)
    record["Name and taxonomic classification"]["LPSN"]["species"] = "Different species"
    with pytest.raises(ValueError, match="unexpected sidecar schema"):
        verifier.check_saved(row, [(0, record)], sidecar)
    del sidecar["leads"]
    verifier.check_saved(row, [(0, record)], sidecar)


def test_single_case_reads_only_its_frozen_occurrence_and_preserves_phase_closure(
        verifier, monkeypatch, tmp_path, capsys):
    selector = importlib.import_module("bacdive_citation_cases_20261208")
    selection = selector.select_cases(ROOT)
    cases = tmp_path / "selected.json"
    cases.write_text(json.dumps(selection))
    chosen = next(r for r in selection["batch"] if r["object"].startswith("lpsn:"))
    token = chosen["occurrence_id"].rsplit(":", 1)[1]
    _, record, sidecar = lpsn_case(verifier, chosen)
    raw = tmp_path / "raw.json"
    raw.write_bytes(json.dumps([record]).encode())
    raw_sha = hashlib.sha256(raw.read_bytes()).hexdigest()
    monkeypatch.setattr(verifier, "RAW_SHA", raw_sha)
    sidecar["raw_sha256"] = raw_sha
    store = tmp_path / "store"
    store.mkdir()
    (store / (token + ".json")).write_text(json.dumps(sidecar))
    (store / ("0" * 64 + ".json")).write_text("unrelated")
    argv = ["verify", "--repo-root", str(ROOT), "--raw", str(raw), "--cases", str(cases),
            "--output-dir", str(store), "--phase"]
    monkeypatch.setattr(sys, "argv", [*argv, "case", "--case", token])
    verifier.main()
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["checked"] == 1 and receipt["dispositions"] == {"record_only": 1}
    assert set(receipt["sidecar_sha256"]) == {chosen["occurrence_id"]}
    path = store / (token + ".json")
    original = path.read_text()
    for key, conflicting in [("review_status", "approved"), ("role", "numeric_lpsn_id_verified")]:
        # A last-value-wins reader would still see the expected value for this key.
        prefix = json.dumps(key) + ":"
        path.write_text(original.replace(prefix, f"{prefix} {json.dumps(conflicting)}, {prefix}", 1))
        with pytest.raises(ValueError, match=f"Duplicate JSON key in citation artifact: {key}"):
            verifier.main()
        assert not capsys.readouterr().out
    path.write_text(original)
    for phase in ("canary", "batch"):
        monkeypatch.setattr(sys, "argv", [*argv, phase])
        with pytest.raises(ValueError, match="missing or extra sidecar"):
            verifier.main()
    with pytest.raises(ValueError, match="outside the frozen selection"):
        verifier.read_selection(ROOT, cases, "case", "0" * 64)
    with pytest.raises(ValueError, match="lowercase 64-hex"):
        verifier.read_selection(ROOT, cases, "case", "../escape")
    with pytest.raises(ValueError, match="required only"):
        verifier.read_selection(ROOT, cases, "batch", token)
