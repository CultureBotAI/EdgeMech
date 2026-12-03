"""Disabled mechanical recorder for supplied exposed-applicability inputs.
2026-12-02; issues220/228/267. No source-body inspection or scientific inference.
This prospective source did not perform the historical inspection or assessment.
"""

import argparse
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

READY = False
DIMENSIONS = ("organism", "strain", "phenotype", "measurement", "provenance", "modeling")


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_keys(value, keys):
    require(type(value) is dict and set(value) == set(keys), "Closed metadata structure required")


def hash_value(value):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value), "Exact SHA256 required")


def hash_extent(value):
    exact_keys(value, {"sha256", "bytes"})
    hash_value(value["sha256"])
    require(
        type(value["bytes"]) is int and 0 < value["bytes"] <= 64 * 1024 * 1024,
        "Bounded positive declared extent required",
    )


def safe_text(value, maximum):
    require(
        type(value) is str and 0 < len(value.strip()) <= maximum, "Bounded supplied text required"
    )
    require(
        not any(token in value for token in ("/Users/", "/home/", "/private/", "/tmp/", "file://")),
        "Private path literal refused",
    )
    require(
        re.search(r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", value)
        is None,
        "Native identity literal refused",
    )
    require("\x00" not in value, "NUL text refused")


def validate_metadata(value):
    exact_keys(
        value,
        {
            "profile",
            "source",
            "inspection_receipt",
            "inspected_at_utc",
            "inspection_extent",
            "primary_identity",
            "prior_artifacts",
            "rights",
            "fulltext",
            "quote_capacity",
            "source_body_included",
        },
    )
    require(value["profile"] == "exposed-applicability-metadata/v1", "Metadata profile differs")
    hash_extent(value["source"])
    hash_extent(value["inspection_receipt"])
    require(type(value["inspected_at_utc"]) is str, "Supplied inspection timestamp required")
    parsed = datetime.fromisoformat(value["inspected_at_utc"].replace("Z", "+00:00"))
    require(parsed.tzinfo is not None, "Supplied timestamp timezone required")
    extent = value["inspection_extent"]
    exact_keys(extent, {"kind", "locator", "characters", "fingerprint"})
    require(
        extent["kind"] == "ABSTRACT_PRIMARY_METADATA_ONLY"
        and extent["locator"] == "/resultList/result/0/abstractText",
        "Exact declared inspected extent required",
    )
    require(
        type(extent["characters"]) is int and 0 < extent["characters"] <= 100000,
        "Bounded positive declared character count required",
    )
    hash_value(extent["fingerprint"])
    identity = value["primary_identity"]
    exact_keys(identity, {"doi", "pmid"})
    require(
        type(identity["doi"]) is str
        and re.fullmatch(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+", identity["doi"]),
        "One supplied DOI required",
    )
    require(
        type(identity["pmid"]) is str and re.fullmatch(r"[1-9][0-9]*", identity["pmid"]),
        "One supplied PMID required",
    )
    exact_keys(
        value["prior_artifacts"], {"neutral_assertion", "original_assessment", "subject_supplement"}
    )
    for item in value["prior_artifacts"].values():
        hash_value(item)
    require(
        value["rights"] == value["quote_capacity"] == "UNKNOWN"
        and value["fulltext"] == "UNINSPECTED",
        "This companion preserves the selected unit's explicit limits",
    )
    require(value["source_body_included"] is False, "Source bodies are not accepted")
    return value


def validate_interpretation(value, metadata):
    exact_keys(
        value,
        {
            "profile",
            "source_sha256",
            "author_attribution_sha256",
            "exposure",
            "dimensions",
            "conclusion",
            "source_prose_included",
            "original_judgments_revised",
            "native_admission",
        },
    )
    require(
        value["profile"] == "author-supplied-exposed-applicability/v1",
        "Interpretation profile differs",
    )
    hash_value(value["source_sha256"])
    hash_value(value["author_attribution_sha256"])
    require(
        value["source_sha256"] == metadata["source"]["sha256"],
        "Supplied interpretation/source hash mismatch",
    )
    exact_keys(value["exposure"], {"blind", "prior_exposure_disclosed"})
    require(
        value["exposure"]["blind"] is False
        and value["exposure"]["prior_exposure_disclosed"] is True,
        "Explicit exposed-input attribution required",
    )
    rows = value["dimensions"]
    require(type(rows) is list and len(rows) == len(DIMENSIONS), "Six supplied dimensions required")
    require(
        [row.get("dimension") if type(row) is dict else None for row in rows] == list(DIMENSIONS),
        "Exact ordered dimensions required",
    )
    for row in rows:
        exact_keys(row, {"dimension", "availability", "rationale"})
        safe_text(row["availability"], 200)
        safe_text(row["rationale"], 4000)
    conclusion = value["conclusion"]
    exact_keys(
        conclusion,
        {"scope", "summary", "supports_retained_positive_claim", "supports_opposite_claim"},
    )
    require(conclusion["scope"] == "INSPECTED_EXTENT_ONLY", "Whole-source/case inference refused")
    safe_text(conclusion["summary"], 4000)
    require(
        type(conclusion["supports_retained_positive_claim"]) is bool
        and type(conclusion["supports_opposite_claim"]) is bool,
        "Author-supplied Boolean conclusions required",
    )
    require(
        value["source_prose_included"] is False
        and value["original_judgments_revised"] is False
        and value["native_admission"] is False,
        "No prose selection, original revision or admission accepted",
    )
    return value


def compose(metadata, interpretation):
    validate_metadata(metadata)
    validate_interpretation(interpretation, metadata)
    return {
        "profile": "exposed-applicability-mechanical-companion/v1",
        "status": "SUPPLIED_INTERPRETATION_RECORDED_NOT_SCIENTIFICALLY_VERIFIED",
        "declared_inspection_metadata": json.loads(json.dumps(metadata)),
        "author_supplied_interpretation": json.loads(json.dumps(interpretation)),
        "mechanical_checks": {
            "closed_input_shapes": True,
            "six_dimension_order": True,
            "declared_source_hash_correspondence": True,
            "underlying_source_bytes_or_character_extent_verified": False,
            "publication_identity_independently_verified": False,
            "rationale_or_conclusion_assessed": False,
        },
        "limitations": [
            "The interpretation is supplied by an attributable author, never inferred by this program.",
            "Source, inspection and prior-artifact hashes are declarations; their underlying files are not opened.",
            "Rights, source-wide quotation capacity and full-text scope remain explicitly limited.",
            "Text privacy/prose attestations require separate review; structural checks are not semantic anonymization.",
            "Historical scientific inspection and assessment are not reproduced or retrospectively attributed to this source.",
        ],
        "source_body_reads": 0,
        "scientific_assessments": 0,
        "quotation_selections": 0,
        "native_calls": 0,
        "original_artifact_writes": 0,
        "calibration_credit": 0,
        "production_credit": 0,
    }


def load_json(path, expected):
    require(
        path.is_absolute() and not any(p.is_symlink() for p in (path, *path.parents)),
        "Direct absolute private input required",
    )
    hash_value(expected)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(
            stat.S_ISREG(before.st_mode) and before.st_size <= 1024 * 1024,
            "Bounded regular metadata input required",
        )
        raw = stream.read(1024 * 1024 + 1)
        after = os.fstat(stream.fileno())

    def key(info):
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    require(
        key(before) == key(after) and len(raw) == before.st_size and digest(raw) == expected,
        "Input hash/extent changed",
    )

    def unique(pairs):
        result = {}
        for name, value in pairs:
            require(name not in result, "Duplicate JSON key")
            result[name] = value
        return result

    return json.loads(raw, object_pairs_hook=unique), {"sha256": expected, "bytes": len(raw)}


def write_exclusive(path, raw):
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb"
    ) as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    require(path.read_bytes() == raw, "Private output readback differs")
    return {"sha256": digest(raw), "bytes": len(raw)}


def main():
    require(READY, "Disabled prospective companion")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--metadata-sha256", required=True)
    parser.add_argument("--interpretation", type=Path, required=True)
    parser.add_argument("--interpretation-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    hash_value(args.source_sha256)
    require(digest(Path(__file__).read_bytes()) == args.source_sha256, "Companion source differs")
    metadata, metadata_pin = load_json(args.metadata, args.metadata_sha256)
    interpretation, interpretation_pin = load_json(args.interpretation, args.interpretation_sha256)
    record = compose(metadata, interpretation)
    out = args.output
    require(
        out.is_absolute()
        and not os.path.lexists(out)
        and out.parent.is_dir()
        and not any(p.is_symlink() for p in (out.parent, *out.parent.parents)),
        "Fresh direct private output required",
    )
    require(out.parent.stat().st_uid == os.getuid(), "Owned private parent required")
    require(
        all(out != p and out not in p.parents for p in (args.metadata, args.interpretation)),
        "Output/input alias refused",
    )
    record.update(
        recorded_at_utc=datetime.now(timezone.utc).isoformat(),
        producer_sha256=args.source_sha256,
        actual_input_byte_checks={"metadata": metadata_pin, "interpretation": interpretation_pin},
    )
    out.mkdir(mode=0o700)
    raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    pin = write_exclusive(out / "COMPANION.json", raw)
    load_json(args.metadata, args.metadata_sha256)
    load_json(args.interpretation, args.interpretation_sha256)
    print(json.dumps({"output": pin, "scientific_assessments": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
