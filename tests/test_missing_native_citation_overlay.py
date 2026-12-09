"""Exercise native-NA preservation and independent-owner boundaries for the #465 successor."""

import importlib
import sqlite3
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    module = importlib.import_module("assign_missing_native_strain_citations_20261209")
    monkeypatch.setattr(module, "release_source", lambda reader, row: "source#record=7")
    return module


@pytest.fixture
def fixture():
    original = dict(
        ordinal=101,
        occurrence_id="original-101",
        row_sha256="original-hash",
        assembly="GCF_01.1",
        native_row=7,
        native_bacdive_id="NA",
        native_bacdive_id_class="empty_bacdive_id",
        raw_record_candidates=[],
        held_in_join_policy=False,
    )
    candidate = dict(
        qualified=True,
        plausible=True,
        raw_index=5,
        bacdive_id=18,
        independent_anchor=True,
        exact_gtdb_strain=True,
        same_gss_name=True,
        exact_deposit_namespaces=["A", "B"],
        conflicting_raw_deposits=[],
    )
    case = dict(
        source=deepcopy(original),
        source_record="source#record=7",
        disposition="independent_corroborated_record",
        raw_candidates=[candidate],
        plausible_raw_indices=[5],
        independent_record_bibliography=dict(raw_index=5, bacdive_id=18),
        gtdb=dict(source="GTDB", data_ordinal=6),
    )
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE records(record_index INTEGER,bacdive_id INTEGER)")
        db.execute("INSERT INTO records VALUES(5,18)")
        yield case, original, SimpleNamespace(db=db)


def test_recovered_owner_is_not_a_native_assignment(audit, fixture):
    result = audit.decision_entry(*fixture)
    assert result["native_bacdive_id"] == "NA"
    assert not result["direct_native_bacdive_assignment"]
    assert result["bacdive_id"] == 18 and result["citation_record_indices"] == [5]


def test_unmatched_record_retains_empty_assignment(audit, fixture):
    case, original, reader = fixture
    case.update(
        disposition="no_corroborated_raw_record",
        plausible_raw_indices=[],
        independent_record_bibliography=None,
    )
    case["raw_candidates"][0]["qualified"] = False
    case["raw_candidates"][0]["plausible"] = False
    result = audit.decision_entry(case, original, reader)
    assert result["citation_record_indices"] == [] and "bacdive_id" not in result


@pytest.mark.parametrize(
    "change",
    [
        "native_replacement",
        "wrong_ordinal",
        "plausible_second",
        "hidden_plausible",
        "wrong_source",
        "conflict",
        "one_namespace",
        "held_with_owner",
    ],
)
def test_detects_false_native_or_independent_binding(audit, fixture, change):
    case, original, reader = fixture
    if change == "native_replacement":
        original["native_bacdive_id"] = case["source"]["native_bacdive_id"] = "18"
    elif change == "wrong_ordinal":
        case["source"]["ordinal"] += 1
    elif change == "plausible_second":
        case["plausible_raw_indices"].append(7)
    elif change == "hidden_plausible":
        case["raw_candidates"].append(dict(raw_index=7, qualified=False, plausible=True))
    elif change == "wrong_source":
        case["source_record"] = "source#record=17"
    elif change == "conflict":
        case["raw_candidates"][0]["conflicting_raw_deposits"].append("A 555")
    elif change == "one_namespace":
        case["raw_candidates"][0]["exact_deposit_namespaces"] = ["A", "A"]
    else:
        case.update(disposition="no_corroborated_raw_record", independent_record_bibliography=None)
    with pytest.raises(ValueError):
        audit.decision_entry(case, original, reader)
