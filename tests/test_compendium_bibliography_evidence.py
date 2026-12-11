"""Exercise separately owned row bibliography and the public source-delivery boundary."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compendium_bibliography_evidence_20261211 import (  # noqa: E402
    NEUTRAL,
    check_bibliography,
    delivered_files,
    digest,
)


def bibliography(data, line=3):
    return {"physical_line": line, "row_sha256": digest(data.splitlines(keepends=True)[2]),
            "file_sha256": digest(data), "fields": {"ref_id": "8", "ref_type": "doi", "reference": "doi.org/10.1234/demo"}}


TABLE = b"ref_id,ref_type,reference\n7,url,https://example.org/\n8,doi,doi.org/10.1234/demo\n"


def test_reference_table_typed_position_and_unique_owner():
    check_bibliography(TABLE, bibliography(TABLE))


@pytest.mark.parametrize("mutation", ["duplicate", "different_article", "float_position", "different_row"])
def test_altered_bibliographic_reference(mutation):
    data = TABLE + TABLE.splitlines(keepends=True)[2] if mutation == "duplicate" else TABLE
    item = bibliography(data, 3.0 if mutation == "float_position" else 3)
    if mutation == "different_article":
        item["fields"]["reference"] += "2"
    if mutation == "different_row":
        item["row_sha256"] = digest(b"other")
    with pytest.raises(ValueError):
        check_bibliography(data, item)


def delivery():
    files = {name: name.encode() for name in NEUTRAL}
    files["neutral_manifest"] = "".join(
        f"{digest(files[name])}  neutral/{name}\n" for name in sorted(NEUTRAL)
    ).encode()
    names = sorted(NEUTRAL)
    groups = [{"files": ns, "source_bytes": sum(len(files[n]) for n in ns), "whole_exact": True}
              for ns in (names[:2], names[2:])]
    return files, {"neutral_manifest_sha256": digest(files["neutral_manifest"]), "actual_source_delivery": {
        "groups": groups, "source_truncations": 0, "additional_positive_sources": 0, "source_recovery_required": False,
        "article_abstract_pdf_image_read": False, "upstream_whole_tables_generator_model_authorities_read": False}}


def test_recorded_delivery():
    files, case = delivery()
    assert set(delivered_files(case, files.__getitem__)) == NEUTRAL


@pytest.mark.parametrize("mutation", ["repeated", "read", "size_type", "changed"])
def test_delivery_scope(mutation):
    files, case = delivery()
    details = case["actual_source_delivery"]
    group = details["groups"][0]
    if mutation == "repeated":
        group["files"].append(group["files"][0])
    if mutation == "read":
        details["article_abstract_pdf_image_read"] = True
    if mutation == "size_type":
        group["source_bytes"] = float(group["source_bytes"])
    if mutation == "changed":
        files["PAPER-LOCATOR.md"] += b"additional"
    with pytest.raises(ValueError):
        delivered_files(case, files.__getitem__)
