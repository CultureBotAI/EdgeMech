"""Verify native CSV data-record positions and the scope of a single-cell read."""

import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from project_microbedecoder_source_record_20261211 import project  # noqa: E402


def test_source_record_uses_parsed_records_and_verifies_entire_member(tmp_path):
    raw = b'id,category,note\r\n1,x,"line one\nline two"\r\n\r\n,,\r\n2,"#A;#B",\xff\r\n'
    path = tmp_path / "database.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("database.csv", raw)
    digest = hashlib.sha256(raw).hexdigest()
    assert project(path, f"sha256:{digest}#record=2", ["id"])["cells"] == {"id": ""}
    locator = f"sha256:{digest}#record=3"
    assert project(path, locator, ["category", "id"]) == {
        "source_record": locator, "member": "database.csv", "cells": {"category": "#A;#B", "id": "2"},
    }
    with pytest.raises(ValueError, match="member differs"):
        project(path, "sha256:" + "0" * 64 + "#record=2", ["id"])
    with pytest.raises(ValueError, match="missing or has the wrong width"):
        project(path, f"sha256:{digest}#record=4", ["id"])
