"""Recurrent work selection, source ownership, and pilot-before-population checks."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import plan_recurrent_pubmed_work_queries_20261211 as plan  # noqa: E402


def candidate(*items, prior="", leads=None):
    return {"native_items": items, "previous_openalex_candidate": prior,
            "registry_leads": [] if leads is None else leads}


def test_requires_recurrence_clear_prior_screen_and_disjoint_reservations():
    rows = {"1": candidate("A", "B"), "2": candidate("C"), "3": candidate("D", "E", prior="x"),
            "4": candidate("F", "G", leads=["L"]), "5": candidate("H", "I"), "6": candidate("J", "K")}
    assert plan.select(rows, {"5"}, {"6"}) == {"1": 2}


@pytest.mark.parametrize("overlap", [("A", "A"), ("B", "C")])
def test_rejects_repeated_pointer_within_or_between_works(overlap):
    with pytest.raises(ValueError, match="Repeated native item"):
        plan.select({"1": candidate("A", "B"), "2": candidate(*overlap)}, set(), set())


@pytest.mark.parametrize("route", ["article_ids", "elocations", "esummary", "contact"])
def test_rejects_contradictory_primary_identifier_or_contact(monkeypatch, route):
    row = {"pmid": "1", "native_items": ["A", "B"], "efetch": {"article_ids": [], "elocations": []},
           "esummary": {"articleids": []}}
    if route == "contact":
        row["request"] = "synthetic@example.invalid"
    elif route == "esummary":
        row["esummary"]["articleids"].append({"idtype": "doi"})
    else:
        row["efetch"][route].append({"type": "doi"})
    monkeypatch.setattr(plan, "measure", lambda inputs, uids, *, require_pii: [row])
    with pytest.raises(ValueError, match="Typed DOI|Contact-like"):
        plan.make_report({}, {"1"}, {"1": 2})


def test_incorrect_saved_pilot_stops_before_remaining_measurements(tmp_path, monkeypatch):
    multiplicities = [6] + [5] * 2 + [4] * 5 + [3] * 37 + [2] * 82
    prior = {str(i): candidate(*(f"/{i}/{j}" for j in range(n))) for i, n in enumerate(multiplicities)}
    data = {"prior": {"by_pmid": prior}, "pmc_plan": {"by_pmid": dict.fromkeys(range(1000, 1080))},
            "pii_plan": {"rows": [{"pmid": str(i)} for i in range(2000, 2073)]}}
    monkeypatch.setattr(plan, "INPUTS", {k: (k, "") for k in data})
    monkeypatch.setattr(plan, "checked_file", lambda path, pin: json.dumps(data[path.name]).encode())
    seen = []

    def probe(inputs, uids, selected):
        seen.append(uids)
        return {"rows": [{"pmid": "0"}]}

    monkeypatch.setattr(plan, "make_report", probe)
    (tmp_path / "query-plan-pilot.json").write_text("{}")
    with pytest.raises(ValueError, match="Saved pilot differs"):
        plan.run("full", tmp_path, tmp_path)
    assert seen == [{"0"}]
