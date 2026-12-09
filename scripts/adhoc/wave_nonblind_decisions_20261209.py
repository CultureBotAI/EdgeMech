"""Read a final-reviewed native wave case with literal six-axis labels (#511, 2026-12-09).

Inputs are the signed-off independent artifact table, native files, prospective
registration and model audit. No canonical category is inferred from native prose.
"""

import gzip
import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from parallel_nonblind_receipts_20261209 import AXIS_ALIASES, actor_name

FORMAT = "edgemech-native-wave-literal-decisions/v1"
FILES = (
    "OWNER-ACCEPTANCE.json",
    "PINS-AND-LOCATORS.json",
    "ASSESSMENT.json",
    "REPORT.md",
    "READBACK.json",
    "completion.json",
)
PASS = "PASS at actual STARTUP / SOURCE-BOUND ASSESSMENT / ARTIFACT / NATIVE-TERMINAL scope"
COMPLETED = {
    "assessment_saved_and_reopened",
    "completed_one_private_nonblind_assessment",
    "assessment_saved_and_author_readback_passed",
    "completed_owner_local_assessment_and_readback",
    "one_private_nonblind_assessment_saved",
}
AXES = {"claim", "literature", "relation", "subject", "object", "source_fidelity"}


def final_table(text, n, identifier):
    title, verdict, *_ = text.split("\n\n")
    core.require(
        title == f"# Independent actual assessment review: {n}"
        and re.search(r"Reviewer /[^\s]+?\. (?:Disposition: )?" + re.escape(PASS) + r"\b", verdict)
        and identifier in text,
        "Wrong independent review scope or identity",
    )
    actor = re.search(r"\bReviewer (/[^\s]+?)\.", verdict)
    core.require(actor, "Missing final independent reviewer")
    refs = {}
    for name in FILES:
        hits = re.findall(
            rf"^\|\s*{re.escape(name)}\s*\|\s*([a-f0-9]{{64}})\s*\|\s*$", text, re.MULTILINE
        )
        core.require(len(hits) == 1, f"Missing or duplicate final pin for {name}")
        refs[name] = hits[0]
    return actor_name(actor[1]), refs


def json_values(doc):
    if isinstance(doc, dict):
        for value in doc.values():
            yield from json_values(value)
    elif isinstance(doc, list):
        for value in doc:
            yield from json_values(value)
    elif isinstance(doc, str):
        yield doc


def check_credit(doc, *, required=True):
    records = [doc] + [doc[key] for key in ("credit", "credits") if key in doc]
    core.require(
        all(isinstance(record, dict) for record in records), "Invalid native credit object"
    )
    for key in ("scientific_workflow", "calibration", "production", "native_literal_proof"):
        aliases = [key, key + "_credit"]
        if key == "scientific_workflow":
            aliases += ["formal_scientific", "formal_scientific_credit", "scientific_credit"]
        values = [record[alias] for record in records for alias in aliases if alias in record]
        core.require(
            (values or not required or key == "native_literal_proof")
            and all(type(value) is int and value == 0 for value in values),
            f"Absent or conflicting native credit: {key}",
        )
    for record in records:
        for key in (
            "blind_input",
            "canonical_save",
            "canonical_SAVE",
            "canonical_write",
            "scientific_approval",
            "calibration_admitted",
            "production_admitted",
            "native_literal_proof_admission",
        ):
            core.require(key not in record or record[key] is False, "Wrong native workflow")


def check_writer(writer, table):
    variants = [
        writer[key]
        for key in ("saved_files_reopened", "saved_file_sha256", "artifact_pins", "reopened_files")
        if key in writer
    ]
    core.require(len(variants) == 1, "Missing or ambiguous writer file table")
    artifacts = variants[0]
    if isinstance(artifacts, list):
        entries = {item["path"]: item for item in artifacts}
        core.require(len(entries) == len(artifacts), "Duplicate writer artifact path")
        artifacts = entries
    for name in FILES[:4]:
        item = artifacts[name]
        digest = item["sha256"] if isinstance(item, dict) else item
        core.require(digest == table[name], f"Writer file identity differs: {name}")


def check_session(owner, end, review):
    actor = owner["native"] if isinstance(owner.get("native"), dict) else owner
    for key in ("thread", "turn"):
        identity = end.get(key, end.get(key + "_id", end.get("native_" + key)))
        core.require(
            isinstance(identity, str)
            and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", identity)
            and identity == actor.get(key, actor.get(key + "_id", owner.get(key + "_id")))
            and identity in review,
            f"Independent {key} identity differs",
        )


def check_completed(end, table):
    core.require(end["status"] in COMPLETED, "Native writer completion is not positive")
    counts = [
        end[key] for key in ("decision_count", "saved_decision_count", "axis_count") if key in end
    ]
    if "decisions_reopened" in end:
        decisions = end["decisions_reopened"]
        core.require(isinstance(decisions, list) and set(decisions) == AXES, "Wrong completed axes")
        counts.append(len(decisions))
    core.require(
        counts and all(type(count) is int and count == 6 for count in counts),
        "Incomplete native decisions",
    )
    for key in ("originals_assessed", "saved_assessment_count", "assessment_count"):
        core.require(
            key not in end or (type(end[key]) is int and end[key] == 1), "Wrong original count"
        )
    tables = [
        end[key] for key in ("outputs_sha256", "artifacts_sha256", "file_sha256") if key in end
    ]
    if tables:
        for files in tables:
            core.require(
                all(files[name] == table[name] for name in FILES[:-1]),
                "Completion file hashes differ",
            )
    for key, name in (("assessment", "ASSESSMENT.json"), ("readback", "READBACK.json")):
        if not tables or key + "_sha256" in end:
            core.require(
                end[key] == name and end[key + "_sha256"] == table[name], "Wrong completed artifact"
            )
        if isinstance(end.get(key), dict):
            core.require(
                end[key]["path"] == name and end[key]["sha256"] == table[name],
                "Conflicting named completion pin",
            )


def literal_decisions(row):
    core.require(("axes" in row) != ("decisions" in row), "Expected one native decision map")
    standard = "axes" in row
    axes = row["axes"] if standard else row["decisions"]
    core.require(
        set(axes) == AXES,
        "Missing native axis",
    )
    result = {}
    for name, axis in axes.items():
        label = axis["category"] if standard else axis["decision"]
        core.require(
            isinstance(label, str)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_ -]*", label)
            and axis["explanation"].strip()
            and axis["uncertainty"].strip()
            and (axis["evidence"] if standard else axis["locators"]),
            "Native decision lacks an authored descriptor or evidence",
        )
        result[AXIS_ALIASES.get(name, name)] = label
    if standard:
        return core.categories(result)
    core.require(
        any(label not in core.CATEGORIES[axis] for axis, label in result.items()),
        "A standard vector under /decisions needs an explicitly registered source layout",
    )
    return result


def verify(root, entry, row, read):
    proof = entry["native"]
    n, identifier = core.identify(entry)
    core.require(
        set(proof)
        == {
            "format",
            "independent_review",
            "registration",
            "model",
            "model_row",
            "model_outcomes",
            "row_pin_pointer",
        }
        and proof["format"] == FORMAT
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None
        and "source_predecessor" not in entry,
        "Unexpected native wave entry",
    )
    review = read(root, proof["independent_review"]).decode()
    reviewer, table = final_table(review, n, identifier)
    case_file = Path(entry["source"]["path"])
    core.require(
        case_file.name == "ASSESSMENT.json" and table[case_file.name] == entry["source"]["sha256"],
        "Independent review did not accept this exact assessment",
    )
    inputs = {
        name: read(root, {"path": str(case_file.with_name(name)), "sha256": digest})
        for name, digest in table.items()
        if name != "ASSESSMENT.json"
    }
    owner = json.loads(inputs["OWNER-ACCEPTANCE.json"])
    writer = json.loads(inputs["READBACK.json"])
    pins = json.loads(inputs["PINS-AND-LOCATORS.json"])
    end = json.loads(inputs["completion.json"])
    reg = json.loads(read(root, proof["registration"]))
    assignment = owner["assignment"] if isinstance(owner.get("assignment"), dict) else owner
    native_registration = assignment.get("registration_sha256")
    native_task = assignment.get("task_sha256")
    if isinstance(owner.get("registration"), dict):
        native_registration = owner["registration"]["sha256"]
    if isinstance(owner.get("task"), dict):
        native_task = owner["task"]["sha256"]
    records = (row, owner, writer, pins, end, reg)
    core.require(
        all(core.identify(d) == (n, identifier) for d in records)
        and all(d.get("origin", "M5") == "M5" for d in records)
        and reg["format"] == "edgemech-private-nonblind-parallel-assessment/1"
        and reg["blind_input"] is False
        and reg["canonical_save"] is False
        and reg["prospective_case_owner"] == owner["owner"] == end["owner"]
        and all("owner" not in d or d["owner"] == owner["owner"] for d in (row, writer))
        and reviewer != actor_name(owner["owner"])
        and native_registration == proof["registration"]["sha256"]
        and native_task == reg["task_sha256"],
        f"Native actor, registration or occurrence differs at {n}",
    )
    prior_dir = case_file.parent.parent / "prior-provenance"
    prior_name = reg["source_review"]
    core.require(Path(prior_name).name == prior_name, "Unexpected source preparation path")
    read(root, {"path": str(prior_dir / prior_name), "sha256": reg["source_review_sha256"]})
    if n == 5826708:
        prior_note = "WAVE216-5826708-CACHE-CAP-001.md"
        prior_sha = "8dddc3be5a6be2bc7da1cf0a910fa97a6a9bb2e1b0d2876afcec06ad7481a30a"
        core.require(
            prior_note in review and prior_sha in review, "Missing historical process limitation"
        )
        read(root, {"path": str(prior_dir / prior_note), "sha256": prior_sha})
    for doc in (reg, row, writer, end):
        check_credit(doc)
    for doc in (owner, pins):
        check_credit(doc, required=False)
    check_writer(writer, table)
    check_session(owner, end, review)
    check_completed(end, table)
    model_ref = proof["model"]
    model = json.loads(gzip.decompress(read(root, model_ref)))
    target = core.at_pointer(model, proof["model_row"])
    row_hash = core.at_pointer(pins, proof["row_pin_pointer"])
    core.require(
        model_ref["sha256"] in set(json_values(pins))
        and core.identify(target) == (n, identifier)
        and target["row_sha256"] == row_hash
        and model["model_version"] == "4.4.2"
        and proof["model_outcomes"]
        == {k: target[k] for k in ("strict_domain", "strict_range", "project_outcome")},
        "Wrong occurrence-level strict and project model comparison",
    )
    return row_hash, literal_decisions(row)
