"""Keep raw panel multiplicity, unrelated native columns and signed EC controls separate."""

import importlib
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("replay_coryne_pal_20261210")


def inputs(list_form=False, key="API coryne", attribution="API Coryne"):
    panel = {"PAL": "+", "other well": "-", "@ref": 11}
    original = {
        "General": {"BacDive-ID": 17},
        "Physiology and metabolism": {
            key: [panel, dict(panel)] if list_form else panel,
            "enzymes": [{"ec": "3.1.3.1", "activity": "+", "@ref": 12}],
        },
        "Reference": [{"@id": 11}, {"@id": 12}],
    }
    root = "/3/Physiology and metabolism/"
    locators = [root + key + "/0", root + key + "/1"] if list_form else [root + key]
    row = {
        "raw_record_index": 3,
        "bacdive_id": 17,
        "original_ec": {"ordinal": 14, "occurrence_id": "test", "row_sha256": "test", "sign": "+"},
        "panels": [
            {
                "attributed_panel": attribution,
                "matched_keys": [key],
                "instances": [
                    {
                        "pointer": p,
                        "fields": [{"field": "PAL", "raw": "+", "pointer": p + "/PAL"}],
                        "references": {"tokens": [{"raw": 11}]},
                    }
                    for p in locators
                ],
            }
        ],
        "automatic_annotations": [
            {
                "attributed_panel": attribution,
                "enzyme_pointer": root + "enzymes/0",
                "ec": "3.1.3.1",
                "activity": "+",
                "references": {"tokens": [{"raw": 12}]},
            }
        ],
    }
    return original, row


@pytest.mark.parametrize("repeated", [False, True])
@pytest.mark.parametrize("panel_name", ["coryne", "nh"])
def test_keeps_raw_parent_and_every_physical_field(tool, repeated, panel_name):
    kit = tool.PANELS[panel_name]
    original, row = inputs(repeated, kit.raw_key, kit.attribution)
    view, evidence = tool.project(original, row, kit)
    assert view["Physiology and metabolism"] == original["Physiology and metabolism"]
    assert [x["owners"] for x in evidence["physical_instances"]] == [[11]] * (2 if repeated else 1)
    assert evidence["raw_panel_container"] == ("list" if repeated else "object")


@pytest.mark.parametrize("field", ["panel_parent", "panel_position", "enzyme_parent"])
def test_bad_identity_fails_before_native(tool, field):
    original, row = inputs(True)
    if field == "panel_parent":
        row["panels"][0]["instances"][0]["references"]["tokens"][0]["raw"] = 12
    elif field == "panel_position":
        row["panels"][0]["instances"][1]["pointer"] = row["panels"][0]["instances"][0]["pointer"]
    else:
        row["automatic_annotations"][0]["references"]["tokens"][0]["raw"] = 11
    with pytest.raises(ValueError):
        tool.project(original, row)


def test_whole_row_comparison_rejects_metadata_drift_on_preserved_ec(tool, tmp_path):
    subject = tool.prior.PREFIX + "17"
    pred = tool.prior.SIGNS["+"]
    pub = "https://bacdive.dsmz.de/strain/17"
    ec = "EC:3.1.3.1"
    for arm in tool.ARMS:
        path = tmp_path / arm / "transformed/bacdive"
        path.mkdir(parents=True)
        label = "old" if arm == "base" else "new"
        (path / "nodes.tsv").write_text(
            "id\tcategory\tname\tdescription\n"
            + f"{tool.WELL}\tbiolink:Procedure\t{label}\t{label}\n"
        )
        source = "infores:bacdive"
        targets = tool.OLD if arm == "base" else tool.NEW
        triples = {(subject, pred, ec, source, pub)}
        triples.update(
            (tool.WELL, "MICRO:0001206", t, "infores:assay-metadata", "") for t in targets
        )
        if arm in ("base", "candidate"):
            triples.update((subject, pred, t, source, pub) for t in targets | {tool.WELL})
        header = "subject\tpredicate\tobject\tprimary_knowledge_source\tpublications\n"
        (path / "edges.tsv").write_text(
            header + "".join("\t".join(t) + "\n" for t in sorted(triples))
        )
    member = {
        "bacdive_id": 17,
        "raw_panel_container": "object",
        "physical_instances": [{"sign": "+"}],
    }
    assert tool.compare(tmp_path, [member])["strain_outcomes"] == {"emitted_signed_well": 1}
    edge_path = tmp_path / "candidate/transformed/bacdive/edges.tsv"
    original = edge_path.read_text()
    key = f"{subject}\t{pred}\t{ec}\tinfores:bacdive\t{pub}"
    assert key in original
    edge_path.write_text(original.replace(key, key + "|another-source"))
    with pytest.raises(ValueError, match="Unexpected removed rows"):
        tool.compare(tmp_path, [member])


@pytest.mark.parametrize("pass_altered_hash", [True, False])
def test_full_refuses_a_modified_pilot_before_source_collection(
    tool, tmp_path, monkeypatch, pass_altered_hash
):
    # The occurrence/source can agree even when actual graph evidence or credit differs.
    genuine = {
        "phase": "canary",
        "originals": [{"ordinal": 14}],
        "graphs": {"base": 22},
        "scientific_credit": 0,
    }
    accepted = tool.digest(json.dumps(genuine).encode())
    monkeypatch.setitem(tool.PANELS, "coryne", replace(tool.CORYNE, accepted_canary=accepted))
    altered = dict(genuine, scientific_credit=1)
    candidate = tmp_path / "pilot.json"
    candidate.write_bytes(json.dumps(altered).encode())
    asserted = tool.digest(candidate.read_bytes()) if pass_altered_hash else accepted
    args = [
        "replay",
        "compare",
        "--phase",
        "full",
        "--accepted-canary",
        str(candidate),
        "--canary-sha256",
        asserted,
    ]
    for key in ("kg-code", "kg-data", "roster", "base-kit", "candidate-kit", "out"):
        args.extend(["--" + key, str(tmp_path / key)])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(
        tool, "select", lambda *a: pytest.fail("cohort input opened before verifying pilot")
    )
    with pytest.raises(ValueError):
        tool.main()


def test_nh_full_refuses_coryne_pilot_before_reading_the_roster(tool, tmp_path, monkeypatch):
    args = [
        "replay",
        "compare",
        "--panel",
        "nh",
        "--phase",
        "full",
        "--accepted-canary",
        str(tmp_path / "pilot.json"),
        "--canary-sha256",
        tool.CORYNE.accepted_canary,
    ]
    for key in ("kg-code", "kg-data", "roster", "base-kit", "candidate-kit", "out"):
        args.extend(["--" + key, str(tmp_path / key)])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(tool, "checked", lambda *a: pytest.fail("accepted a different kit's pilot"))
    with pytest.raises(ValueError, match="complete canary"):
        tool.main()
