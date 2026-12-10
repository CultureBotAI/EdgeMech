"""Task18 regressions: verify exact external scopes and conflicting ledger identities."""

import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
sys.path.insert(0, str(SCRIPTS))

import task18_deposit_assessments_20261210 as deposit  # noqa: E402


@pytest.mark.parametrize("bad", ["../other", "/absolute", "repeated"])
def test_rejects_invalid_or_repeated_bundle_members(bad):
    line = "a" * 64 + "  " + bad + "\n"
    with pytest.raises(ValueError):
        deposit.members((line * 2 if bad == "repeated" else line).encode())


def decision(table=False):
    values = dict(
        claim="SUPPORTED_AS_STATED",
        literature="PARTIAL",
        relation="UNRESOLVED",
        subject_node="UNRESOLVED",
        object_node="CORRECT",
        source_fidelity="SUPPORTED",
    )
    lines = (
        [f"| {a} | {v} |" for a, v in values.items()]
        if table
        else ["The saved values are " + "; ".join(f"{a} {v}" for a, v in values.items()) + "."]
    )
    text = "\n\n".join(
        [
            "# Independent final readback — Task18 occurrence7",
            f"Reviewer. PASS at {deposit.PASS_SCOPE} scope.",
            "occurrence-7",
            "\n".join(lines),
            "| REPORT.md | " + "a" * 64 + " |",
        ]
    )
    return text, values


@pytest.mark.parametrize("table", [False, True])
def test_preserves_prose_or_table_vectors(table):
    text, values = decision(table)
    assert "PASS" in deposit.signed_decision(
        text, 7, "occurrence-7", {"REPORT.md": "a" * 64}, values
    )
    for old, new in [
        ("PARTIAL", "SUPPORTS"),
        ("PASS at", "HOLD at"),
        ("occurrence-7", "occurrence-17"),
        ("a" * 64, "b" * 64),
    ]:
        with pytest.raises(ValueError):
            deposit.signed_decision(
                text.replace(old, new), 7, "occurrence-7", {"REPORT.md": "a" * 64}, values
            )


def test_requires_new_ordinal_and_id_outside_all_prior_inventories(tmp_path, monkeypatch):
    prior = {n: {"occurrence_id": str(n)} for n in range(63)}
    rows = [
        {"ordinal": n, "occurrence_id": str(n), "native_extent": "authored_narrative"}
        for n in range(62, 74)
    ]
    monkeypatch.setattr(
        deposit.core,
        "pinned",
        lambda _, h: json.dumps({"rows": rows}).encode() if h == deposit.PRIOR_SHA else b"frozen\n",
    )
    monkeypatch.setattr(deposit.core, "historical_pairs", lambda _: {100: "historical"})

    def calc(n, oid):
        return deposit.summarize(tmp_path, prior, {n: {"occurrence_id": oid}}, {n})

    assert calc(80, "new")["distinct_current_authored"] == 75
    for n, oid in [
        (62, "new"),
        (73, "new"),
        (80, "73"),
        (100, "new"),
        (80, "historical"),
        (80, "frozen"),
    ]:
        with pytest.raises(ValueError, match="overlaps"):
            calc(n, oid)


def test_anchor_and_digest_come_from_one_predecessor_snapshot(tmp_path, monkeypatch):
    previous = tmp_path / "prior.json"
    original = json.dumps({"anchor_sha256": "first"}).encode()
    previous.write_bytes(original)
    read = Path.read_bytes

    def replace_after_read(path):
        payload = read(path)
        path.write_bytes(b'{"anchor_sha256": "replacement"}')
        return payload

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    result = deposit.manifest(tmp_path, previous, [])
    assert result["anchor_sha256"] == "first"
    assert result["previous"] == {"path": previous.name, "sha256": deposit.core.sha(original)}
