"""Verify a native parallel cell-shape decision for the #494 census (2026-12-09).

Consume authenticated author, evidence, writer and independent-final-review
receipts. Return the physical source-row digest and the author's six categories.
The append manifest stores the separately checked strict/project model results.
"""

import gzip
import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core

FORMAT = "edgemech-native-parallel-shape-receipts/v1"
AXIS_ALIASES = {"subject": "subject_node", "object": "object_node"}
NAMES = {
    "owner_acceptance": "OWNER-ACCEPTANCE.json",
    "pins": "PINS-AND-LOCATORS.json",
    "report": "REPORT.md",
    "readback": "READBACK.json",
}


def actor_name(value):
    name = value.strip().rstrip("/").rsplit("/", 1)[-1].strip().casefold()
    core.require(name, "Empty native actor name")
    return name


def validate_final_review(text, number, identifier, owner, files):
    paragraphs = text.split("\n\n")
    proof = [
        part
        for part in paragraphs
        if part.startswith("Review clock:")
        and re.search(rf"\boriginal\s*{number}(?!\d)", part)
        and "PASS within that scope." in part
    ]
    core.require(len(proof) == 1, "Independent native final pass missing")
    reviewer = re.search(r"\bReviewer:(/[^\s]+?)\. Scope:", proof[0])
    core.require(
        reviewer and actor_name(reviewer[1]) != actor_name(owner["owner"]),
        "Missing or conflicting independent reviewer",
    )
    core.require(
        f"Full original identity {identifier.rsplit(':', 1)[-1]}, ordinal{number}," in text
        and f"Native UUID{owner['native_thread_id']}, turn{owner['native_turn_id']}." in text
        and f"task SHA{owner['task_sha256']} was independently matched" in text,
        "Independent identity or task binding differs",
    )
    for name, data in files.items():
        matches = re.findall(
            rf"^\|\s*{re.escape(name)}\s*\|\s*(\d+)\s*\|\s*([0-9a-f]{{64}})\s*\|$",
            text,
            re.MULTILINE,
        )
        core.require(matches == [(str(len(data)), core.sha(data))], f"Final review differs: {name}")


def verify(root, entry, row, data, read):
    proof = entry["native"]
    core.require(
        set(proof) == {"format", *NAMES, "independent_review", "model", "model_outcomes"}
        and proof["format"] == FORMAT
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None
        and "source_predecessor" not in entry,
        "Unexpected native parallel manifest",
    )
    files = {"ASSESSMENT.json": data}
    for key, name in NAMES.items():
        core.require(Path(proof[key]["path"]).name == name, f"Wrong artifact role: {key}")
        files[name] = read(root, proof[key])
    owner = json.loads(files["OWNER-ACCEPTANCE.json"])
    pins = json.loads(files["PINS-AND-LOCATORS.json"])
    writer = json.loads(files["READBACK.json"])
    number, identifier = core.identify(entry)
    core.require(
        all(core.identify(record) == (number, identifier) for record in (row, pins, owner, writer))
        and all(record.get("origin", "M5") == "M5" for record in (row, pins, owner, writer))
        and row["review_type"] == "private_nonblind_six_axis_assessment"
        and owner["assignment"]
        == "Private nonblind six-axis assessment of one original using previously prepared sources"
        and owner["dispatch_owner"] == "Root"
        and row["blind_input"] is False
        and row["canonical_save"] is False
        and not any(k in row for k in ("supersedes_sha256", "predecessor_sha256"))
        and row["owner"] == owner["owner"] == writer["owner"]
        and owner["owner"].strip()
        and row["evidence_index"] == "PINS-AND-LOCATORS.json"
        and all(
            owner[k] == writer[k] and re.fullmatch(r"[0-9a-f-]{36}", owner[k])
            for k in ("native_thread_id", "native_turn_id")
        ),
        "Parallel native occurrence, owner or workflow differs",
    )
    for key in ("scientific_workflow", "calibration", "production"):
        for credit in (row["credits"][key], owner[key + "_credit"], writer[key + "_credit"]):
            core.require(type(credit) is int and credit == 0, "Unexpected native workflow credit")
    expected_writer = {
        name: {"bytes": len(blob), "sha256": core.sha(blob)}
        for name, blob in files.items()
        if name != "READBACK.json"
    }
    core.require(
        writer["worker_files_reopened"] == expected_writer, "Writer artifact hashes differ"
    )
    final_text = read(root, proof["independent_review"]).decode()
    validate_final_review(final_text, number, identifier, owner, files)
    for key in ("reservation", "registration", "task"):
        member = Path(owner[key]).name
        digests = [d for p, d in pins["whole_files"].items() if Path(p).name == member]
        core.require(digests == [owner[key + "_sha256"]], f"Different native {key} registration")
    axes = row["axes"]
    core.require(
        set(axes) == {"claim", "literature", "relation", "subject", "object", "source_fidelity"},
        "Unexpected native axis names",
    )
    for axis in axes.values():
        core.require(
            axis["evidence"].strip() and axis["limits"].strip() and axis["locators"],
            "Missing authored evidence or limits",
        )
        for pointer in axis["locators"]:
            core.require(
                pointer.startswith("/evidence/") and core.at_pointer(pins, pointer) is not None,
                "Unbound native evidence locator",
            )
    categories = core.categories({AXIS_ALIASES.get(k, k): v for k, v in axes.items()})
    edge = pins["evidence"]["release"]["edge"]
    core.require(
        edge["ordinal"] == number
        and edge["member"] == row["original"]["member"] == core.MEMBER
        and edge["copy"] == "RELEASE-ROW.tsv",
        "Wrong physical release evidence",
    )
    row_hashes = [
        digest
        for p, digest in pins["whole_files"].items()
        if Path(p).parts[-2:] == (f"case-{number}", edge["copy"])
    ]
    core.require(len(row_hashes) == 1, "Missing unique physical source-row pin")
    ref = pins["evidence"]["model"]
    core.require(
        proof["model"]["sha256"] == pins["whole_files"][ref["audit_file"]],
        "Model audit differs from native evidence index",
    )
    model = json.loads(gzip.decompress(read(root, proof["model"])))
    match = core.at_pointer(model, ref["row"])
    core.require(
        core.identify(match) == (number, identifier)
        and match["row_sha256"] == row_hashes[0]
        and model["model_version"] == ref["audit_version"]
        and match["relation"] == row["original"]["relation"]
        and match["object_curie"] == row["original"]["object"]
        and proof["model_outcomes"]
        == {k: match[k] for k in ("strict_domain", "strict_range", "project_outcome")},
        "Model operands or separate strict/project outcomes differ",
    )
    return row_hashes[0], categories
