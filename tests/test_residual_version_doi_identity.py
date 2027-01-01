"""Exact matching of BacDive record ID, DOI position and encoded version."""

import importlib
from pathlib import Path

import pytest


@pytest.mark.parametrize(("record_id", "doi", "status", "date_revision"), [
    (7, "10.13145/bacdive7.20240229.9.2", "same_record_version_doi", "2024-02-29 / 9.2"),
    (7, "10.13145/bacdive7.20240510.9", "same_record_version_doi", "2024-05-10 / 9"),
    (7, "10.13145/BacDive7.20231130.1.10", "same_record_version_doi", "2023-11-30 / 1.10"),
    (7, "10.13145/bacdive70.20241212.9.2", "different_embedded_record_id", None),
    (7, "10.13145/bacdive7.20230229.9.2", "invalid_encoded_date", None),
    (7, "10.13145/bacdive7.20241212.9.2-extra", "unrecognized_version_doi", None),
    (7, "10.1234/example", "unrecognized_version_doi", None),
    (7, "", "missing_or_nonscalar_version_doi", None),
    (7, None, "missing_or_nonscalar_version_doi", None),
    (7, ["10.13145/bacdive7.20241212.9.2"], "missing_or_nonscalar_version_doi", None),
])
def test_version_identity(monkeypatch, record_id, doi, status, date_revision):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    checker = importlib.import_module("check_residual_bacdive_record_versions_20261211")
    assert checker.version_identity(record_id, doi) == (status, date_revision)
