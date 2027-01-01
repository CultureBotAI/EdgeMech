"""Regression checks for the portable PMID bibliography overlay, PR 1677."""

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/append_registered_bibliography_20261213.py"


def replay(tmp_path, defect="", pilot=False):
    work = ["doi\tlabel", "10.1/a\tA", "10.1/b\tB"]
    item = ["item_pointer\tv11_bacdive_id\tnative_role\tpmid\teffective_doi_after_three_acta\trecord_pointer"]
    typed = ["pointer\tbacdive_id\tsource_role\tpmid\tdoi\traw_index\tseries\traw_doi_spelling"]
    targets = []
    for index, (pmid, doi) in enumerate([("10", ""), ("10", ""), ("11", "10.1/a"), ("12", "10.1/b")]):
        record = str(index + 101)
        pointer = f"/{index}/External links/literature/0"
        item.append(f"{pointer}\t{record}\tbibliography\t{pmid}\t{doi}\t/{index}")
        inherited = "10.1/b" if defect == "changed doi" and index == 2 else doi
        raw_index = 99 if defect == "wrong record" and index == 3 else index
        typed.append(f"{pointer}\t{record}\tbibliography\t{pmid}\t{inherited}\t{raw_index}\tpmid_item\t")
        if pmid == "10":
            targets.append({"item_pointer": pointer, "bacdive_id": record})
    if defect == "missing typed row":
        del typed[2]
    if defect == "truncated work":
        work[-1] = "10.1/b"
    if defect == "omitted target":
        targets.pop()
    args = [sys.executable, str(SCRIPT)]
    pins = []
    for name, rows in [("works", work), ("items", item), ("typed", typed)]:
        path = tmp_path / (name + ".tsv.gz")
        path.write_bytes(gzip.compress(("\n".join(rows) + "\n").encode()))
        pins.append(hashlib.sha256(path.read_bytes()).hexdigest())
        args.extend(["--" + name, str(path)])
    if defect == "wrong digest":
        pins[0] = "0" * 64
    evidence = tmp_path / "source.json"
    evidence.write_text(json.dumps({"work": {"article_doi": "10.1/c", "pmid": "10",
                                             "attribution_role": "registered article"},
                                    "native_bibliography": targets}))
    args.extend(["--evidence", str(evidence), "--evidence-sha256",
                 hashlib.sha256(evidence.read_bytes()).hexdigest(), "--predecessor-sha256s",
                 *pins, "--output", str(tmp_path / "out")])
    if pilot:
        args.extend(["--pilot-pointer", targets[0]["item_pointer"]])
    return subprocess.run(args, capture_output=True, text=True)


@pytest.mark.parametrize(("pilot", "assigned"), [(True, 3), (False, 4)])
def test_assigned_positions(tmp_path, pilot, assigned):
    result = replay(tmp_path, pilot=pilot)
    assert result.returncode == 0, result.stderr
    receipt = json.loads((tmp_path / "out/summary.json").read_text())
    assert receipt["assigned_pmid_only_items"] == assigned
    assert receipt["mode"] == ("pilot" if pilot else "full")
    assert receipt["work_keys"] == 3


@pytest.mark.parametrize(("defect", "reason"), [
    ("wrong digest", "predecessor digest mismatch"),
    ("omitted target", "source omits or changes native positions"),
    ("changed doi", "inherited PMID-only positions disagree"),
    ("missing typed row", "missing target bibliography position"),
    ("wrong record", "wrong native record"),
    ("truncated work", "work row width differs"),
])
def test_inconsistent_input_rejected(tmp_path, defect, reason):
    result = replay(tmp_path, defect)
    assert result.returncode != 0
    assert reason in result.stderr
    assert not (tmp_path / "out").exists()
