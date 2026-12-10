"""Read a source-bound native deposit assessment and its independent final table, 2026-12-10.

Inputs are the authenticated append manifest and the original native files. Return
the physical row digest and the six authored categories under the actual pass scope.
"""

import json
import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from wave_nonblind_decisions_20261209 import check_credit

FORMAT = "edgemech-native-deposit-final-table/v1"
RELATION_FIELDS = ("primary_judgment_basis", "strict_biolink_semantics", "project_convention")
OUTPUTS = (
    "OWNER-ACCEPTANCE.json",
    "ASSESSMENT.json",
    "REPORT.md",
    "EVIDENCE-PINS.json",
    "READBACK.json",
    "completion.json",
    "NATIVE-FINAL.md",
)
DISPOSITION = {
    "own_case_evidence_artifacts_and_native_terminal": "PASS",
    "observed_input_boundary": "PASS",
    "unqualified_process_pass": False,
    "os_level_confinement_certified": False,
    "pre_use_producer_tracking_certified": False,
    "historical_ingest_limit": "UNKNOWN_NOT_ASSUMED_UNLIMITED",
    "endpoint_pre_use_tracking": "PRE_USE_TRACKING_NOT_CERTIFIED",
    "exposed": True,
}


def verify(root, entry, row, read):
    n, identifier = core.identify(entry)
    proof = entry["native"]
    core.require(
        set(proof) == {"format", "final", "registration", "addenda", "independent_disposition"}
        and proof["independent_disposition"] == DISPOSITION
        and entry["case_pointer"] == ""
        and entry["supersedes_sha256"] is None,
        "Unsupported native deposit proof or acceptance scope",
    )
    final = read(root, proof["final"]).decode()
    title, verdict, *_ = final.split("\n\n")
    core.require(
        title == f"# Independent final readback: nonblind pilot{n}"
        and re.search(
            r"Reviewer /[^\s]+?\. PASS at OWN-CASE EVIDENCE / SIX-AXIS ARTIFACT / OBSERVED INPUT BOUNDARY / NATIVE TERMINAL scope\b",
            verdict,
        )
        and "not an unqualified process-provenance PASS" in verdict
        and identifier in final,
        "Wrong final independent case, verdict or process scope",
    )
    folder = Path(entry["source"]["path"]).parent
    pins = {}
    docs = {}
    for name in OUTPUTS:
        hits = re.findall(rf"^\| {re.escape(name)} \| ([a-f0-9]{{64}}) \|$", final, re.M)
        core.require(len(hits) == 1, f"Missing or duplicate independent pin for {name}")
        pins[name] = hits[0]
        payload = read(root, {"path": str(folder / name), "sha256": hits[0]})
        if name.endswith(".json"):
            docs[name] = json.loads(payload)
    core.require(
        entry["source"]["sha256"] == pins["ASSESSMENT.json"] and row == docs["ASSESSMENT.json"],
        "Different native source",
    )
    owner, writer, end = (
        docs[name] for name in ("OWNER-ACCEPTANCE.json", "READBACK.json", "completion.json")
    )
    evidence = docs["EVIDENCE-PINS.json"]
    registration = json.loads(read(root, proof["registration"]))
    core.require(
        row.get("review_mode") == "nonblind"
        and row.get("exposed") is True
        and registration["blind"] is False
        and registration["canonical_save"] is False
        and end["status"] == "complete"
        and end["role"] == "nonblind"
        and "nonblind" in owner["role"]
        and owner["original_ordinal"] == n
        and all(doc["occurrence_id"] == identifier for doc in (registration, evidence, owner, end))
        and all(doc["ordinal"] == n for doc in (registration, evidence, end))
        and all(doc.get("origin", "M5") == "M5" for doc in (*docs.values(), registration)),
        "Wrong native case, exposure, origin or role",
    )
    for doc in (row, writer, registration, owner, end):
        check_credit(doc)
    verify_input_scope(row, writer, registration, owner, evidence)
    core.require(
        writer["saved_substantive_artifacts_sha256"] == {k: pins[k] for k in OUTPUTS[:4]}
        and end["artifact_sha256"] == {k: pins[k] for k in OUTPUTS[:5]}
        and all(
            end[k] == pins[name]
            for k, name in (
                ("assessment_sha256", "ASSESSMENT.json"),
                ("report_sha256", "REPORT.md"),
                ("readback_sha256", "READBACK.json"),
            )
        ),
        "Wrong assessor readback or completion evidence",
    )
    identity = row["original_identity"]
    core.require(
        identity == writer["original_identity"] == evidence["verified_scope"]["release_identity"]
        and identity["row_sha256"] == registration["row_sha256"]
        and identity["ordinal"] == n
        and identity["occurrence_id"] == identifier
        and identity["release_manifest_sha256"] == core.MANIFEST
        and identity["member_sha256_from_manifest"] == core.MEMBER_SHA,
        "Different released original",
    )
    verify_addenda(root, proof, final, n, read)
    return identity["row_sha256"], checked_categories(row, writer, final)


def verify_input_scope(row, writer, registration, owner, evidence):
    """Require the two native accounts of input access to support the limited boundary pass."""
    inputs = writer["input_readback"]
    counts = (
        owner["new_literal_quotation_allowance"],
        registration["quote_allowance"],
        row["new_literal_quotations"],
        evidence["new_literal_quotations"],
        evidence["source_acquisitions"],
    )
    core.require(
        all(type(value) is int and value == 0 for value in counts)
        and evidence["outside_allowlist_access_attempts"] == []
        and evidence["input_read_failures"] == []
        and inputs["attempted_access_outside_allowlist"] == []
        and inputs["input_read_failures"] == [],
        "Reported access, acquisition or quotation differs from the independent pass scope",
    )
    allowed = owner["research_inputs"]
    opened = evidence["opened_inputs"]
    verified = inputs["verified_against_manifest"]
    count = registration["allowed_research_files"]
    core.require(
        type(count) is int
        and count > 0
        and evidence["verified_scope"]["manifest_members"] == count
        and isinstance(allowed, list)
        and isinstance(verified, list)
        and isinstance(opened, dict)
        and count == len(allowed) == len(verified) == len(opened)
        and set(allowed) == set(verified) == set(opened)
        and all(member["manifest_match"] is True for member in opened.values()),
        "Authorized, opened and readback-verified input rosters differ",
    )


def checked_categories(row, writer, final):
    """Require agreement of the independently read table, native writer and source decisions."""
    axes = core.categories(row["axes"])
    checks = writer["category_checks"]
    core.require(
        len(checks) == len(axes)
        and all(check["member"] is True and check["report_matches"] is True for check in checks)
        and {check["key_path"]: check["saved_value"] for check in checks}
        == {f"axes.{k}.category": v for k, v in axes.items()}
        and all(
            re.findall(rf"^\| axes\.{k}\.category \| ([A-Z_]+) \|$", final, re.M) == [v]
            and row["axes"][k]["reasoning"]
            and row["axes"][k]["locators"]
            for k, v in axes.items()
        )
        and writer["three_relation_fields_present"] is True
        and all(row["axes"]["relation"][key] for key in RELATION_FIELDS),
        "Six authored categories or mapping basis differ from the native readback",
    )
    return axes


def verify_addenda(root, proof, final, n, read):
    addenda = proof["addenda"]
    core.require(
        set(addenda) == {"caller", "start", "preparation", "triage"},
        "Incomplete independent scope evidence",
    )
    text = {}
    for role, ref in addenda.items():
        text[role] = read(root, ref).decode()
        core.require(
            f"{Path(ref['path']).name} SHA256 {ref['sha256']}" in final, "Unbound scope addendum"
        )
    registration = proof["registration"]
    core.require(
        f"| control/{Path(registration['path']).name} | {registration['sha256']} |"
        in text["caller"]
        and text["caller"].startswith("# Independent prospective input/source/caller review:")
        and text["start"].startswith(
            f"# Independent actual-start review: single nonblind pilot{n}\n"
        )
        and "preparation: observed operation and provenance limits"
        in text["preparation"].splitlines()[0]
        and "pre-use tracking/review" in final
        and "not OS-level path confinement certification" in final,
        "Registration or limits not bound by independent source",
    )
    session = re.findall(r"\bSession UUID([0-9a-f-]{36}); turn([0-9a-f-]{36})", text["start"])
    core.require(
        len(session) == 1 and f"Actual session UUID{session[0][0]}, turn{session[0][1]}" in final,
        "Actual start and terminal do not identify the same native assessor session",
    )
    triage = json.loads(text["triage"])
    core.require(
        triage["case"] == n
        and {f["status"] for f in triage["findings"]}
        == {"CONFIRMED_MISSING_SAME_CONTEXT_MEASUREMENT", "PRE_USE_TRACKING_NOT_CERTIFIED"}
        and any(
            f.get("historical_ingest_limit") == DISPOSITION["historical_ingest_limit"]
            for f in triage["findings"]
        ),
        "Historical preparation limits differ",
    )
