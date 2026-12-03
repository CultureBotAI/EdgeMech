#!/usr/bin/env python3
"""Pinned, private three-source context metadata preparation; issues 220/228/267."""

import argparse
import ast
import copy
import datetime
import hashlib
import json
import os
import re
import stat
from pathlib import Path, PurePosixPath

PROFILE = "edgemech-neutral-three-subject-contexts/request-v1"
METADATA_PROFILE = "edgemech-neutral-three-subject-contexts/metadata-v1"
INPUTS = {"selector", "manifest", "metadata", "v4_adapter", "binding", "author"}
IDS = {"subject-ncbi", "subject-biolink-4.4.0", "subject-biolink-4.4.2"}
INSPECTION_FIELDS = {
    "origin", "identifiers", "representation_sha256s", "source_review",
    "inspected_extent", "observations", "inferences", "limitations", "exposure",
    "inspected_at", "inspection_time_basis",
}
SOURCE_KINDS = {
    "source_record": "record_content", "prediction_database": "database",
    "genome_annotation": "database", "taxon_authority": "authority", "ontology": "authority",
}
MAX_BYTES = 8 * 1024 * 1024
HASH = re.compile(r"[0-9a-f]{64}")
FORBIDDEN_KEYS = {
    "rationale", "rating", "verdict", "answer", "assessment", "category", "six_dimensions", "session_id", "thread_id",
    "turn_id", "native_uuid", "existing_native_uuid", "selected_quote", "quote",
}
FORBIDDEN_TEXT = (
    "/Users/", "/home/", "/private/", "/tmp/", "\\Users\\", "/root/",
    "UNRESOLVED", "CORRECT", "SUPPORTED_IN",
)


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def closed(value, fields, label):
    require(type(value) is dict and set(value) == set(fields), "Invalid " + label + " fields")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def decode(raw):
    def invalid_constant(_):
        raise ValueError("Nonfinite JSON value")
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_constant)


def relative(value):
    require(type(value) is str and bool(value), "Missing relative path")
    path = PurePosixPath(value)
    require(
        bool(path.parts) and not path.is_absolute() and str(path) == value
        and all(part not in {".", ".."} for part in path.parts)
        and "\\" not in value and "\x00" not in value,
        "Unsafe relative path",
    )
    return value


def absolute(value):
    require(type(value) is str and bool(value), "Missing absolute private path")
    path = Path(value)
    require(path.is_absolute() and str(path) == value and ".." not in path.parts,
            "Expected absolute private path")
    require(not any(p.is_symlink() for p in (path, *path.parents)), "Indirect private path")
    return path


def read(path, expected, size=None):
    require(HASH.fullmatch(expected or "") is not None, "Expected explicit SHA256")
    absolute(str(path))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_BYTES, "Bounded file required")
        raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(stream.fileno())
    require(
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode)
        == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode)
        and len(raw) == before.st_size,
        "Input changed during read",
    )
    require(sha(raw) == expected and (size is None or len(raw) == size), "Input pin differs")
    return raw


def literal_constants(text):
    result = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name not in {"INSPECTION_FIELDS", "SOURCE_KINDS"}:
                continue
            require(name not in result, "Duplicate context contract declaration")
            try:
                result[name] = ast.literal_eval(node.value)
            except (ValueError, TypeError) as error:
                raise ValueError("Context contract must be a literal") from error
    return result


def neutral_check(value):
    if isinstance(value, dict):
        require(not set(value) & FORBIDDEN_KEYS, "Scientific answer or native identity field")
        for item in value.values():
            neutral_check(item)
    elif isinstance(value, list):
        for item in value:
            neutral_check(item)
    elif isinstance(value, str):
        require(not any(token in value for token in FORBIDDEN_TEXT), "Non-neutral text")


def instant(value):
    require(type(value) is str, "Explicit timestamp required")
    parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(parsed.tzinfo is not None, "Timestamp timezone required")
    return parsed


def nonempty(value):
    require(type(value) is str and value.strip(), "Nonempty metadata string required")
    return value


def validate_metadata(metadata, case, old_rows, prepared):
    closed(metadata, {
        "profile", "case_id", "occurrence_id", "historical_inspection", "records",
        "provenance_receipts",
    }, "neutral metadata")
    require(metadata["profile"] == METADATA_PROFILE, "Wrong metadata profile")
    require(
        metadata["case_id"] == case["case_id"] and metadata["occurrence_id"] == case["occurrence_id"],
        "Original case/occurrence differs",
    )
    neutral_check(metadata)
    history = metadata["historical_inspection"]
    closed(history, {"started_at_utc", "finished_at_utc"}, "historical inspection")
    start, finish = instant(history["started_at_utc"]), instant(history["finished_at_utc"])
    require(start <= finish <= instant(prepared), "Historical/preparation time order differs")
    require(type(metadata["provenance_receipts"]) is list and metadata["provenance_receipts"],
            "Explicit metadata provenance required")
    for receipt in metadata["provenance_receipts"]:
        closed(receipt, {"label", "sha256", "bytes"}, "metadata receipt")
        nonempty(receipt["label"])
        require(HASH.fullmatch(receipt["sha256"] or "") is not None
                and type(receipt["bytes"]) is int and receipt["bytes"] > 0, "Invalid metadata receipt")
    records = metadata["records"]
    require(type(records) is list and len(records) == 3, "Exactly three contexts required")
    require({row.get("inspection_id") for row in records} == IDS, "Context identity/multiplicity differs")
    for row in records:
        closed(row, {
            "inspection_id", "evidence_id", "input", "source_kind", "source_version", "locator",
            "extent", "representation", "identifiers", "reference", "selection", "inspection_limits",
        }, "neutral source metadata")
        require(type(row["evidence_id"]) is str
                and row["evidence_id"].startswith("ctx-" + case["case_id"] + "-" + row["inspection_id"] + "-")
                and re.fullmatch(r"[A-Za-z0-9_.:-]+", row["evidence_id"]) is not None,
                "Explicit case/source evidence identity required")
        closed(row["input"], {"path", "sha256"}, "raw input pin")
        path = relative(row["input"]["path"])
        member = old_rows[path]
        require(
            row["input"]["sha256"] == member["sha256"] == case["primary_inputs"][path],
            "Raw/member/primary source pins differ",
        )
        require(row["source_kind"] in SOURCE_KINDS, "Unknown source kind")
        limits = row["inspection_limits"]
        closed(limits, {"maintained_parser_executed", "external_imports_followed",
                        "definition_prose_reproduced", "raw_dtd_preserved"}, "inspection limits")
        require(all(limits[key] is False for key in (
            "maintained_parser_executed", "external_imports_followed", "definition_prose_reproduced",
        )) and limits["raw_dtd_preserved"] is (
            True if row["inspection_id"] == "subject-ncbi" else None
        ), "Historical method declarations differ")
        version = row["source_version"]
        common = {"member_version", "original_generating_authority_version"}
        if row["inspection_id"] == "subject-ncbi":
            closed(version, common | {"retrieved_at", "record_update_date"}, "NCBI version")
            require(row["source_kind"] == "taxon_authority"
                    and row["representation"] == "ncbi_taxaset_xml", "Wrong NCBI representation")
            closed(row["selection"], {"taxon_id"}, "NCBI selection")
            taxon = row["selection"]["taxon_id"]
            require(type(taxon) is str and taxon.isdecimal() and int(taxon) > 0, "Invalid taxon identity")
            identifier = "NCBITaxon:" + taxon
            require(row["identifiers"] == [identifier] and row["reference"] == identifier,
                    "NCBI explicit identifiers differ")
            nonempty(version["retrieved_at"])
            nonempty(version["record_update_date"])
            require(row["extent"] == {}, "Unexpected NCBI stanza claim")
        else:
            closed(version, common | {"header_version"}, "Biolink version")
            require(row["source_kind"] == "ontology"
                    and row["representation"] == "biolink_model_yaml", "Wrong model representation")
            require(version["header_version"] == row["inspection_id"].removeprefix("subject-biolink-"),
                    "Model header/selected version differs")
            require(row["selection"] == {"collection": "classes", "key": "organism taxon"},
                    "Model selection differs")
            require(row["identifiers"] == ["biolink:OrganismTaxon", "Biolink-Model:" + version["header_version"]]
                    and row["reference"] == "https://w3id.org/biolink/vocab/", "Model identifiers differ")
            closed(row["extent"], {"start_line", "end_line", "stanza_sha256"}, "model extent")
            extent = row["extent"]
            require(type(extent["start_line"]) is int and type(extent["end_line"]) is int
                    and 0 < extent["start_line"] <= extent["end_line"]
                    and HASH.fullmatch(extent["stanza_sha256"] or "") is not None, "Invalid extent")
        require(version["member_version"] == member["version"]
                and version["original_generating_authority_version"] is None,
                "Member version differs or generating version invented")
        nonempty(row["locator"])
    return records, history, finish.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def documents(request, inputs, prepared):
    selector, manifest, metadata = (decode(inputs[name]) for name in ("selector", "manifest", "metadata"))
    fields = literal_constants(inputs["v4_adapter"].decode())
    require(fields.get("INSPECTION_FIELDS") == INSPECTION_FIELDS
            and fields.get("SOURCE_KINDS") == SOURCE_KINDS, "Frozen context contract differs")
    require('prior._read(root, _pin(details["source_review"]), inputs)' in inputs["v4_adapter"].decode(),
            "Source-review hash-read contract differs")
    require('primary.get(item["source_review"]["path"])' in inputs["binding"].decode(),
            "Source-review primary-binding contract differs")
    require(bool(inputs["author"]), "Missing pinned author source")
    require(len(manifest["files"]) == 427 and len(selector["cases"]) == 10, "Original package scope differs")
    old_rows = {row["path"]: row for row in manifest["files"]}
    require(len(old_rows) == 427, "Duplicate original member")
    matched = [case for case in selector["cases"] if case["case_id"] == request["case_id"]]
    require(len(matched) == 1, "Unique original case required")
    case = matched[0]
    require(case["context_classifications"] == [], "Original contexts must be empty")
    records, history, inspected_at = validate_metadata(metadata, case, old_rows, prepared)
    prefix = relative(request["output_prefix"])
    output, payloads, additions = {}, [], []
    for row in records:
        iid, raw = row["inspection_id"], row["input"]
        member = old_rows[raw["path"]]
        if iid == "subject-ncbi":
            observations = [
                "The retained source is an NCBI TaxaSet XML snapshot; the historical inspection selected TaxId"
                + row["selection"]["taxon_id"] + ".",
                "The selected inspection extent includes taxon identity, name, rank, parent, lineage and record date fields.",
                "The raw DTD declaration was preserved; the historical inspection did not execute the maintained taxonomy fact parser.",
            ]
        else:
            observations = [
                "The retained Biolink-Model header records version " + row["source_version"]["header_version"]
                + " and vocabulary identifier https://w3id.org/biolink/vocab/.",
                "The historical inspection selected classes['organism taxon'] at the recorded line extent.",
                "The selected stanza fingerprint was retained without reproducing definition prose or following external imports.",
            ]
        inferences = ["No new scientific inference or category is asserted by this metadata record."]
        limitations = [
            "The inspected snapshot is not established as the original transform's generating authority version.",
            "This is a record of prior exposed inspection, not a new or blind inspection by a future reviewer.",
            "Eligibility is none; these inputs grant no qualified proof, category, phenotype or relation capability.",
            "Actual future canonical assessment/dimension/finding links must be supplied by the author, not inferred from these transport records.",
        ]
        recipient = prefix + "/source-reviews/" + iid + ".json"
        require(recipient not in old_rows and recipient not in case["primary_inputs"], "New context path already exists")
        review = {
            "schema": "private-neutral-nonpaper-source-review/v1",
            "status": "PROSPECTIVE_CONTEXT_SOURCE_RECORD_NOT_NATIVE_ADMITTED",
            "case_id": case["case_id"], "occurrence_id": case["occurrence_id"],
            "input": raw, "source_kind": row["source_kind"], "retained_member": member,
            "source_version": row["source_version"], "inspection_locator": row["locator"],
            "inspection_extent_metadata": row["extent"],
            "historical_inspection": {
                **history,
                "provenance": "Prior exposed inspection; detailed author/review attribution is retained in coordinator-only preparation evidence.",
                "fresh_inspection_claimed": False,
                "method_limits": row["inspection_limits"],
            },
            "observations": observations, "inferences": inferences, "limitations": limitations,
            "eligibility": "none", "prepared_at_utc": prepared,
            "preparation_kind": "Neutral projection of established source, version and inspection metadata; no source body was reopened.",
        }
        neutral_check(review)
        name = iid + ".source-review.json"
        output[name] = review
        source_review = {"path": recipient, "sha256": sha(encode(review))}
        classification = {"input": raw, "source_kind": row["source_kind"], "source_review": source_review}
        details = {
            "origin": "Retained " + row["source_kind"] + " input, with neutral metadata from a prior exposed inspection.",
            "identifiers": row["identifiers"], "representation_sha256s": [raw["sha256"]],
            "source_review": source_review, "inspected_extent": row["locator"],
            "observations": observations, "inferences": inferences, "limitations": limitations,
            "exposure": "Prior inspection was exposed. This metadata is not a fresh or blind reviewer assessment and carries no previous scientific ratings or selected witnesses.",
            "inspected_at": inspected_at,
            "inspection_time_basis": "Historical inspection interval " + history["started_at_utc"]
            + " through " + history["finished_at_utc"]
            + "; finished instant expressed as UTC-Z. Retrieval, record-update and preparation times are distinct.",
        }
        require(set(details) == INSPECTION_FIELDS, "Closed inspection payload differs")
        for key in ("observations", "inferences", "limitations", "identifiers", "representation_sha256s"):
            require(details[key] and len(details[key]) == len(set(details[key])), "Duplicate/empty inspection list")
        payload = {
            "inspection_id": iid, "classification": classification, "inspection": details,
            "inspection_sha256": sha(canonical(details)),
            "canonical_evidence_proposal": {
                "evidence_id": row["evidence_id"],
                "kind": "authority", "reference": row["reference"], "locator": row["locator"],
                "accessed_at": inspected_at, "support": "context_only", "snapshot_sha256": raw["sha256"],
                "summary": "Neutral source/version/inspection context with eligibility none; no scientific assessment or qualification is transferred.",
            },
            "actual_author_links": {"axes": None, "dimensions": None, "finding_ids": None},
            "link_status": "UNISSUED: genuine author links and adoption required; this is not an authored catalog.",
        }
        neutral_check(payload)
        payloads.append(payload)
        additions.append({"path": recipient, "role": "source_review", "sha256": source_review["sha256"],
                          "visibility": "coordinator_only"})
    successor = copy.deepcopy(selector)
    selected = next(case for case in successor["cases"] if case["case_id"] == request["case_id"])
    selected["context_classifications"] = [item["classification"] for item in payloads]
    selected["primary_inputs"].update({item["path"]: item["sha256"] for item in additions})
    restored = copy.deepcopy(successor)
    selected = next(case for case in restored["cases"] if case["case_id"] == request["case_id"])
    selected["context_classifications"] = []
    for item in additions:
        del selected["primary_inputs"][item["path"]]
    require(restored == selector, "Unrelated selector data changed")
    output["SELECTOR.successor.json"] = successor
    output["CONTEXT-PAYLOADS.neutral.json"] = {
        "status": "PROSPECTIVE_NEUTRAL_CONTEXT_PAYLOADS_NOT_AN_AUTHORED_CATALOG", "records": payloads,
    }
    output["PACKAGE-FRAGMENT.json"] = {
        "status": "PRIVATE_PROSPECTIVE_THREE_SOURCE_REVIEW_DELTA_NOT_FROZEN_OR_GRANTED",
        "original427_members": manifest["files"],
        "original427_members_canonical_sha256": sha(canonical(manifest["files"])),
        "additional_members": additions,
        "prospective_data_member_subtotal_excluding_later_selector_and_freeze_products": 430,
        "candidate_selector_sha256": sha(encode(successor)),
        "proposed_recipient_selector_path": prefix + "/package/initial-execution-selector.json",
        "actual_freeze_or_intake": None, "actual_own_read_grant": None,
    }
    return output


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def produce(request_path, request_sha256):
    request_raw = read(request_path, request_sha256)
    request = decode(request_raw)
    closed(request, {"profile", "input_root", "output_root", "inputs", "case_id", "output_prefix"}, "request")
    require(request["profile"] == PROFILE, "Wrong request profile")
    root, out = absolute(request["input_root"]), absolute(request["output_root"])
    require(root.is_dir() and out.parent.is_dir() and out != root and root not in out.parents,
            "Output must be separate from input root")
    require(not os.path.lexists(out), "Existing output or partial attempt preserved")
    nonempty(request["case_id"])
    relative(request["output_prefix"])
    closed(request["inputs"], INPUTS, "pinned input map")
    loaded, pins = {}, {}
    for name, item in request["inputs"].items():
        closed(item, {"path", "sha256", "bytes"}, "input record")
        path = root / relative(item["path"])
        require(type(item["bytes"]) is int and 0 < item["bytes"] <= MAX_BYTES, "Invalid input size")
        loaded[name] = read(path, item["sha256"], item["bytes"])
        pins[name] = {"path": str(path), "sha256": item["sha256"], "bytes": item["bytes"]}
    prepared = datetime.datetime.now(datetime.timezone.utc).isoformat()
    output = documents(request, loaded, prepared)
    out.mkdir(mode=0o700)
    created = {}
    for name, value in output.items():
        raw = encode(value)
        fd = os.open(out / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        created[name] = {"sha256": sha(raw), "bytes": len(raw)}
    require(read(request_path, request_sha256) == request_raw, "Request changed")
    for name, item in pins.items():
        require(read(Path(item["path"]), item["sha256"], item["bytes"]) == loaded[name], "Input changed")
    receipt = {
        "profile": "private-neutral-context-preparation/v1", "prepared_at_utc": prepared,
        "input_pins": pins, "output_pins": created,
        "source_sha256": sha(Path(__file__).read_bytes()),
        "request_sha256": request_sha256,
        "operations": {"raw_body_reads": 0, "project_imports": 0, "native_calls": 0, "quotes": 0,
                       "ledger_changes": 0, "freezes_or_grants": 0},
        "limits": "Pinned metadata projection requires independent factual review; hashes are not scientific approval.",
    }
    fd = os.open(out / "PREPARATION.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as stream:
        stream.write(encode(receipt))
        stream.flush()
        os.fsync(stream.fileno())
    return {"status": "PRIVATE_METADATA_PREPARED_NOT_NATIVE_ADMITTED", "files": len(created) + 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(produce(args.request, args.request_sha256), sort_keys=True))


if __name__ == "__main__":
    main()

