"""Exercise the current, historical and inconclusive release outcomes for #640 (2026-12-10)."""

import hashlib
import importlib
import io
import json
from pathlib import Path

import pytest


@pytest.fixture
def check(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_opposed_well_release_20261210")


def graph(check, arm):
    n = check.native
    observations = [
        (
            n.SUBJECT,
            pred,
            obj,
            pred,
            "infores:bacdive",
            "observation",
            "https://bacdive.dsmz.de/strain/6810",
        )
        for obj, pred in n.expected_edges(arm)
    ]
    annotations = [
        (n.ASSAYS[0], n.EC),
        (n.ASSAYS[0], n.GO),
        (n.ASSAYS[1], n.ACID_EC),
        (n.ASSAYS[1], n.ACID_GO),
    ]
    if arm == "september":
        annotations.extend([(n.ASSAYS[2], n.EC), (n.ASSAYS[2], n.GO)])
    return observations + [
        (
            well,
            "MICRO:0001206",
            obj,
            "MICRO:0001206",
            "infores:assay-metadata",
            "knowledge_assertion",
            "",
        )
        for well, obj in annotations
    ]


def tsv(rows):
    header = (
        "subject predicate object relation primary_knowledge_source knowledge_level publications"
    )
    return (
        "\t".join(header.split()) + "\n" + "".join("\t".join(row) + "\n" for row in rows)
    ).encode()


def envelope(data):
    return json.dumps(
        {
            "manifest_version": 1,
            "provenance": {"commit": "test"},
            "members": {
                "merged-kg_nodes.tsv": {},
                "merged-kg_edges.tsv": {
                    "rows": len(data.splitlines()) - 1,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                },
            },
        }
    ).encode()


def run(check, rows):
    data = tsv(rows)
    manifest = envelope(data)
    return check.verify(manifest, hashlib.sha256(manifest).hexdigest(), io.BytesIO(data))


@pytest.mark.parametrize(
    ("arm", "label", "count"),
    [
        ("fixed-new", "corrected_signature", 11),
        ("september", "historical_signature", 15),
    ],
)
def test_reference_signatures_and_physical_identity(check, arm, label, count):
    rows = graph(check, arm)
    other = list(rows[0])
    other[4] = "infores:other"
    data = tsv([other, *rows])
    result = run(check, [other, *rows])
    assert result["disposition"] == label
    assert len(result["witnesses"]) == count
    assert result["edge_member"]["rows"] == count + 1
    for witness in result["witnesses"]:
        physical = data.splitlines(keepends=True)[witness["ordinal"]]
        assert hashlib.sha256(physical).hexdigest() == witness["row_sha256"]


@pytest.mark.parametrize(
    "change",
    [
        "duplicate",
        "missing",
        "wrong_source",
        "wrong_relation",
        "unbound_observation",
        "residual_annotation",
    ],
)
def test_partial_and_duplicate_matches_never_pass(check, change):
    rows = graph(check, "fixed-new")
    head = list(rows[0])
    if change == "duplicate":
        rows.append(head)
    elif change == "missing":
        rows.pop()
    elif change == "residual_annotation":
        rows.append(graph(check, "september")[-1])
    else:
        head[{"wrong_source": 4, "wrong_relation": 3, "unbound_observation": 6}[change]] = (
            "different"
        )
        rows[0] = head
    assert run(check, rows)["disposition"] == "different_or_incomplete_signature"


def test_whole_member_and_manifest_are_authenticated(check):
    body = tsv(graph(check, "fixed-new"))
    manifest = envelope(body)
    with pytest.raises(ValueError, match="independent pin"):
        check.verify(manifest, "f" * 64, io.BytesIO(body))
    with pytest.raises(ValueError, match="Complete edge member"):
        check.verify(manifest, hashlib.sha256(manifest).hexdigest(), io.BytesIO(body + b"other\n"))
