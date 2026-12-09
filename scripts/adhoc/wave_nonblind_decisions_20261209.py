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
SCOPED_FORMAT = "edgemech-native-wave-scoped-decisions/v1"
# These independently signed reports explicitly qualify the scope of their pass.
# Authenticate the source and its disposition together, including operational holds.
SCOPED_REPORTS = {
    5986435: (
        "75cf86ad659dc070e9a6fb8463144e3ac0056c5717c9a8dec3d5ded1765c015f",
        "unqualified_input_isolation_process_hold",
        "Startup scope caveat remains",
    ),
    6594951: (
        "15ac94fa279f14b06e5d56e8714f166fdf611c4b0916b46061c6bda5467cc760",
        "source_count_corrected_process_coverage_limited",
        "Original source-preparation count failure",
    ),
    6943894: (
        "7b7813a82f1a6f1b3c1b6808733cec7adda6837978acd0e1c0830870667c05d8",
        "historical_access_operational_hold",
        "WAVE216-6943894-ACCESS-001 remains HOLD/open",
    ),
    6977070: (
        "e2c5b7e0472e2820163435c50155c61d80bc741db3d090815f742272ae93e637",
        "unqualified_input_isolation_process_hold",
        "HOLD for unqualified input isolation/process acceptance",
    ),
}
TRIAGE_SHA = "956463845851fa501c69478c011cdccd24e309ff7ce64b83ff768f68002f3f82"
INPUT_SCOPE = {
    5986435: (
        "INDEPENDENT-5986435-INPUT-SCOPE-ADDENDUM-01.md",
        "74fbe5d51960bb06b88cc1400ae70f142d57cb987b69003510f6b173dd8a7610",
    ),
    6977070: (
        "INDEPENDENT-6977070-INPUT-SCOPE-FINDING-01.md",
        "3c5cb147d5808ad1b9cbe75237b5560eaa572f8e274c40a91c85703e923a602f",
    ),
}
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
    "assessor_saved_and_reopened_one_nonblind_assessment",
    "one_private_nonblind_assessment_saved_and_reopened",
    "worker_assessment_saved_and_reopened",
}
AXES = {"claim", "literature", "relation", "subject", "object", "source_fidelity"}


def final_table(text, n, identifier, *, report_format=FORMAT, disposition=None):
    scoped = report_format == SCOPED_FORMAT
    core.require(
        report_format in {FORMAT, SCOPED_FORMAT} and scoped == (n in SCOPED_REPORTS),
        "Unregistered review format for this occurrence",
    )
    core.require(
        isinstance(disposition, dict) if scoped else disposition is None,
        "Wrong type of independent disposition",
    )
    title, verdict, *_ = text.split("\n\n")
    if not scoped:
        core.require(
            title == f"# Independent actual assessment review: {n}"
            and re.search(
                r"Reviewer /[^\s]+?\. (?:Disposition: )?" + re.escape(PASS) + r"\b", verdict
            ),
            "Wrong independent review scope or identity",
        )
    else:
        expected_sha, process, marker = SCOPED_REPORTS[n]
        expected = {
            "own_case_evidence_artifacts_and_native_terminal": "PASS",
            "unqualified_process_pass": False,
            "process_disposition": process,
        }
        if n in INPUT_SCOPE:
            expected["scope_finding_sha256"] = INPUT_SCOPE[n][1]
            expected["root_triage_sha256"] = TRIAGE_SHA
        core.require(
            core.sha(text.encode()) == expected_sha
            and title.endswith(f", original {n}")
            and "PASS " in verdict
            and marker in text
            and disposition == expected
            and disposition["unqualified_process_pass"] is False,
            "Scope or process disposition differs from the reviewed authority",
        )
    core.require(identifier in text, "Wrong independent occurrence")
    actor = re.search(r"\bReviewer (/[^\s]+?)\.", verdict)
    core.require(actor, "Missing final independent reviewer")
    refs = {}
    for name in FILES + (("NATIVE-FINAL.md",) if scoped else ()):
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


def check_credit(doc, *, required=True, scoped=False):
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
            numeric_counter = (
                scoped
                and key == "canonical_SAVE"
                and record is not doc
                and type(record.get(key)) is int
                and record[key] == 0
            )
            core.require(
                key not in record or record[key] is False or numeric_counter,
                "Wrong native workflow",
            )


def check_writer(writer, table):
    variants = [
        writer[key]
        for key in (
            "saved_files_reopened",
            "saved_file_sha256",
            "artifact_pins",
            "reopened_files",
            "saved_files",
            "files_sha256",
            "files_reopened_sha256",
            "persisted",
        )
        if key in writer
    ]
    core.require(len(variants) == 1, "Missing or ambiguous writer file table")
    artifacts = variants[0]
    if isinstance(artifacts, list):
        entries = {item.get("path", item.get("name")): item for item in artifacts}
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
        end[key]
        for key in ("decision_count", "saved_decision_count", "axis_count", "axes_saved")
        if key in end
    ]
    for key in ("decisions_reopened", "axes_reviewed"):
        if key not in end:
            continue
        decisions = end[key]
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
        end[key]
        for key in ("outputs_sha256", "artifacts_sha256", "file_sha256", "files_sha256")
        if key in end
    ]
    if "files_relative_to_this_directory" in end:
        lines = end["files_relative_to_this_directory"]
        expected = {f"{table[name]}  {name}" for name in FILES[:-1]}
        core.require(
            isinstance(lines, list) and len(lines) == len(expected) and set(lines) == expected,
            "Completion file hashes differ",
        )
        tables.append({name: table[name] for name in FILES[:-1]})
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


def literal_decisions(row, pointer=None):
    core.require(("axes" in row) != ("decisions" in row), "Expected one native decision map")
    standard = "axes" in row
    axes = row["axes"] if standard else row["decisions"]
    if pointer is not None:
        core.require(
            pointer == ("/axes" if standard else "/decisions"), "Wrong authored decision pointer"
        )
    core.require(
        set(axes) == AXES,
        "Missing native axis",
    )
    result = {}
    for name, axis in axes.items():
        if pointer is not None:
            core.require(
                ("category" in axis) != ("decision" in axis), "Missing or conflicting native labels"
            )
            label = axis.get("category", axis.get("decision"))
        else:
            label = axis["category"] if standard else axis["decision"]
        core.require(
            isinstance(label, str)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_ -]*", label)
            and axis["explanation"].strip()
            and axis["uncertainty"].strip()
            and (axis["evidence"] if standard and pointer is None else axis["locators"]),
            "Native decision lacks an authored descriptor or evidence",
        )
        result[AXIS_ALIASES.get(name, name)] = label
    if pointer is not None:
        return result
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
    scoped = proof["format"] == SCOPED_FORMAT
    if scoped:
        core.require(
            isinstance(proof.get("independent_disposition"), dict)
            and proof.get("decision_pointer") in ("/axes", "/decisions"),
            "Scoped review requires a disposition map and an authored decision pointer",
        )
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
        | ({"independent_disposition", "decision_pointer"} if scoped else set())
        and proof["format"] in {FORMAT, SCOPED_FORMAT}
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None
        and "source_predecessor" not in entry,
        "Unexpected native wave entry",
    )
    review = read(root, proof["independent_review"]).decode()
    reviewer, table = final_table(
        review,
        n,
        identifier,
        report_format=proof["format"],
        disposition=proof.get("independent_disposition"),
    )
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
    if scoped and "original" in owner:
        core.require(
            type(owner["original"]) is int and owner["original"] == n,
            "Different native owner ordinal",
        )
        owner = {"ordinal": n, **owner}
        records = (row, owner, writer, pins, end, reg)
    core.require(
        all(core.identify(d) == (n, identifier) for d in records)
        and all(d.get("origin", "M5") == "M5" for d in records)
        and reg["format"] == "edgemech-private-nonblind-parallel-assessment/1"
        and reg["blind_input"] is False
        and reg["canonical_save"] is False
        and reg["prospective_case_owner"] == owner["owner"] == end["owner"]
        and all("owner" not in d or d["owner"] == owner["owner"] for d in (row, writer))
        and (not scoped or "reviewer" not in row or row["reviewer"] == owner["owner"])
        and reviewer != actor_name(owner["owner"])
        and native_registration == proof["registration"]["sha256"]
        and native_task == reg["task_sha256"],
        f"Native actor, registration or occurrence differs at {n}",
    )
    prior_dir = case_file.parent.parent / "prior-provenance"
    prior_name = reg["source_review"]
    core.require(Path(prior_name).name == prior_name, "Unexpected source preparation path")
    read(root, {"path": str(prior_dir / prior_name), "sha256": reg["source_review_sha256"]})
    if scoped and n in INPUT_SCOPE:
        detail, digest = INPUT_SCOPE[n]
        read(root, {"path": str(prior_dir / detail), "sha256": digest})
        triage = json.loads(
            read(
                root,
                {"path": str(prior_dir / "ROOT-INPUT-SCOPE-TRIAGE-01.json"), "sha256": TRIAGE_SHA},
            )
        )
        owned = [f for f in triage["findings"] if f["id"] == f"WAVE216-{n}-INPUT-SCOPE-001"]
        core.require(
            len(owned) == 1
            and owned[0]["sha256"] == digest
            and owned[0]["separate_own_case_review"] == proof["independent_review"]["sha256"]
            and "unqualified own-case isolation HOLD" in owned[0]["disposition"],
            "Missing case-bound isolation finding",
        )
    if n == 5826708:
        prior_note = "WAVE216-5826708-CACHE-CAP-001.md"
        prior_sha = "8dddc3be5a6be2bc7da1cf0a910fa97a6a9bb2e1b0d2876afcec06ad7481a30a"
        core.require(
            prior_note in review and prior_sha in review, "Missing historical process limitation"
        )
        read(root, {"path": str(prior_dir / prior_note), "sha256": prior_sha})
    for doc in (reg, row, writer, end):
        check_credit(doc, scoped=scoped)
    for doc in (owner, pins):
        check_credit(doc, required=False, scoped=scoped)
    check_writer(writer, table)
    check_session(owner, end, review)
    check_completed(end, table)
    model_ref = proof["model"]
    model = json.loads(gzip.decompress(read(root, model_ref)))
    target = core.at_pointer(model, proof["model_row"])
    row_hash = core.at_pointer(pins, proof["row_pin_pointer"])
    core.require(
        any(
            value == model_ref["sha256"]
            or (
                scoped
                and value.startswith(model_ref["sha256"] + "  ")
                and value.endswith("/" + model_ref["path"])
            )
            for value in json_values(pins)
        )
        and core.identify(target) == (n, identifier)
        and target["row_sha256"] == row_hash
        and model["model_version"] == "4.4.2"
        and proof["model_outcomes"]
        == {k: target[k] for k in ("strict_domain", "strict_range", "project_outcome")},
        "Wrong occurrence-level strict and project model comparison",
    )
    decisions = literal_decisions(row, proof.get("decision_pointer"))
    if scoped:
        for key in ("decisions_reopened", "reopened_categories"):
            if key in writer:
                expected = {
                    AXIS_ALIASES.get(name, name): label for name, label in writer[key].items()
                }
                core.require(expected == decisions, "Writer and source decision vectors differ")
    return row_hash, decisions
