"""Regression tests for explicit work/record overlap in the physical witness audit."""

import csv
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    module = importlib.import_module("compare_plan_witness_roles_20261213")
    dst = tmp_path / "full-indexed-work"
    dst.mkdir()

    def write(name, header, data):
        with (dst / name).open("w", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(header)
            writer.writerows(data)

    common = ["ordinal", "occurrence_id", "row_sha256"]
    write("work-witnesses.tsv", ["identifier", *common], [("A", 1, "one", "x"), ("B", 2, "two", "y")])
    write("record-witnesses.tsv", ["bacdive_id", *common], [(10, 1, "one", "x"), (20, 3, "three", "z")])
    write("matching.tsv", ["identifier", "bacdive_id", "ordinal"], [("A", 10, 1)])
    (dst / "summary.json").write_text(json.dumps(dict(unit="indexed-work", only=None,
        obligations=2, missing_records=2, maximum_overlap=1, minimum_originals=3)))
    return module, tmp_path, write


def test_roles_require_the_same_physical_witness(audit):
    module, root, _ = audit
    identities = {}
    _, roles = module.read_unit(root.joinpath, "indexed-work", identities)
    assert roles == {1: "both", 2: "work_only", 3: "record_only"}
    assert identities == {1: ("one", "x"), 2: ("two", "y"), 3: ("three", "z")}


def test_matching_cannot_swap_record_on_shared_ordinal(audit):
    module, root, write = audit
    write("matching.tsv", ["identifier", "bacdive_id", "ordinal"], [("A", 20, 1)])
    with pytest.raises(ValueError, match="Physical overlap"):
        module.read_unit(root.joinpath, "indexed-work", {})


def test_conflicting_identity_between_roles_is_rejected(audit):
    module, root, write = audit
    write("record-witnesses.tsv", ["bacdive_id", "ordinal", "occurrence_id", "row_sha256"],
          [(10, 1, "one", "conflicting"), (20, 3, "three", "z")])
    with pytest.raises(ValueError, match="Conflicting identity"):
        module.read_unit(root.joinpath, "indexed-work", {})
