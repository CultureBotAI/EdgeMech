"""Check that the native deposit census keeps the independent scope and six source labels."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def deposit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("scoped_deposit_nonblind_20261210")


@pytest.mark.parametrize(
    "change", ["none", "duplicate independent label", "wrong writer label", "lost project scope"]
)
def test_requires_agreement_of_three_sources(deposit, change):
    categories = {
        "claim": "SUPPORTED_AS_STATED",
        "literature": "SUPPORTS",
        "relation": "UNRESOLVED",
        "subject_node": "CORRECT",
        "object_node": "CORRECT",
        "source_fidelity": "SUPPORTED",
    }
    row = {
        "axes": {
            k: {"category": v, "reasoning": "source-bound interpretation", "locators": ["source"]}
            for k, v in categories.items()
        }
    }
    row["axes"]["relation"].update(dict.fromkeys(deposit.RELATION_FIELDS, "authored judgment"))
    writer = {
        "three_relation_fields_present": True,
        "category_checks": [
            {
                "key_path": f"axes.{k}.category",
                "saved_value": v,
                "member": True,
                "report_matches": True,
            }
            for k, v in categories.items()
        ],
    }
    final = "\n".join(f"| axes.{k}.category | {v} |" for k, v in categories.items())
    if change == "duplicate independent label":
        final += "\n| axes.relation.category | CORRECT |"
    elif change == "wrong writer label":
        writer["category_checks"][2]["saved_value"] = "CORRECT"
    elif change == "lost project scope":
        row["axes"]["relation"]["project_convention"] = ""
    if change == "none":
        assert deposit.checked_categories(row, writer, final) == categories
    else:
        with pytest.raises(ValueError, match="Six authored"):
            deposit.checked_categories(row, writer, final)


@pytest.mark.parametrize("change", ["none", "swap annexes", "different terminal", "erase cap"])
def test_scope_inputs_have_distinct_registered_roles(deposit, change):
    n, session, turn = 15, "a" * 36, "c" * 36
    registration = {"path": "registration.json", "sha256": "d" * 64}
    bodies = {
        "caller": "# Independent prospective input/source/caller review: pilot\n"
        + f"| control/registration.json | {registration['sha256']} |",
        "start": f"# Independent actual-start review: single nonblind pilot{n}\n"
        + f"Session UUID{session}; turn{turn}",
        "preparation": "# Task preparation: observed operation and provenance limits",
        "triage": json.dumps(
            {
                "case": n,
                "findings": [
                    {"status": "PRE_USE_TRACKING_NOT_CERTIFIED"},
                    {
                        "status": "CONFIRMED_MISSING_SAME_CONTEXT_MEASUREMENT",
                        "historical_ingest_limit": "UNKNOWN_NOT_ASSUMED_UNLIMITED"
                        if change != "erase cap"
                        else "unlimited",
                    },
                ],
            }
        ),
    }
    refs = {k: {"path": k, "sha256": deposit.core.sha(v.encode())} for k, v in bodies.items()}
    final = "\n".join(f"{ref['path']} SHA256 {ref['sha256']}" for ref in refs.values())
    final += "\npre-use tracking/review; not OS-level path confinement certification"
    final += f"\nActual session UUID{session}, turn{turn if change != 'different terminal' else 'e' * 36}"
    if change == "swap annexes":
        refs["start"], refs["preparation"] = refs["preparation"], refs["start"]
    proof = {"registration": registration, "addenda": refs}

    def read(root, ref):
        body = bodies[ref["path"]].encode()
        assert deposit.core.sha(body) == ref["sha256"]
        return body

    if change == "none":
        deposit.verify_addenda(None, proof, final, n, read)
    else:
        with pytest.raises(ValueError):
            deposit.verify_addenda(None, proof, final, n, read)
