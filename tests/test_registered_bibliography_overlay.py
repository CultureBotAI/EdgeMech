"""Regression checks for the portable PMID bibliography overlay, PR 1677."""

import gzip
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/append_registered_bibliography_20261213.py"


def replay(tmp_path, defect="", pilot=False, article_doi="10.1/c"):
    work = ["doi\tlabel", "10.1/a\tA", "10.1/b\tB"]
    item = ["item_pointer\tv11_bacdive_id\tnative_role\tpmid\teffective_doi_after_three_acta\trecord_pointer"]
    typed = ["pointer\tbacdive_id\tsource_role\tpmid\tdoi\traw_index\tseries\traw_doi_spelling"]
    targets = []
    for index, (pmid, doi) in enumerate([("10", ""), ("10", ""), ("11", "10.1/a"),
                                         ("12", "10.1/b"), ("13", "")]):
        if defect == "assigned sibling" and index == 2:
            pmid = "10"
        record = str(index + 101)
        pointer = f"/{index}/External links/literature/0"
        item.append(f"{pointer}\t{record}\tbibliography\t{pmid}\t{doi}\t/{index}")
        inherited = "10.1/b" if defect == "changed doi" and index == 2 else doi
        raw_index = 99 if defect == "wrong record" and index == 3 else index
        typed.append(f"{pointer}\t{record}\tbibliography\t{pmid}\t{inherited}\t{raw_index}\tpmid_item\t")
        if pmid == "10" and not doi:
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
    evidence.write_text(json.dumps({"work": {"article_doi": article_doi, "pmid": "10",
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


def second_registration(tmp_path, pmid="13", index=4):
    evidence = tmp_path / "second.json"
    pointer = f"/{index}/External links/literature/0"
    evidence.write_text(json.dumps({
        "work": {"article_doi": "10.1/d", "pmid": pmid, "attribution_role": "publisher DOI"},
        "native_bibliography": [{"item_pointer": pointer, "bacdive_id": 101 + index}],
    }))
    args = [sys.executable, str(SCRIPT)]
    pins = []
    for option, name in [("works", "work-keys"), ("items", "item-attributions"), ("typed", "typed-positions")]:
        path = tmp_path / "out" / (name + ".tsv.gz")
        args.extend(["--" + option, str(path)])
        pins.append(hashlib.sha256(path.read_bytes()).hexdigest())
    args.extend(["--evidence", str(evidence), "--evidence-sha256",
                 hashlib.sha256(evidence.read_bytes()).hexdigest(), "--predecessor-sha256s", *pins,
                 "--output", str(tmp_path / "next")])
    return subprocess.run(args, capture_output=True, text=True)


def test_second_registration_preserves_prior_columns_and_rows(tmp_path):
    assert replay(tmp_path).returncode == 0
    result = second_registration(tmp_path)
    assert result.returncode == 0, result.stderr
    receipt = json.loads((tmp_path / "next/summary.json").read_text())
    assert (receipt["work_keys"], receipt["assigned_pmid_only_items"]) == (4, 5)
    for name in ("work-keys.tsv.gz", "item-attributions.tsv.gz", "typed-positions.tsv.gz"):
        before = gzip.decompress((tmp_path / "out" / name).read_bytes()).splitlines()
        after = gzip.decompress((tmp_path / "next" / name).read_bytes()).splitlines()
        assert before[0] == after[0]
        if name == "work-keys.tsv.gz":
            assert after[:-1] == before
            assert after[-1].split(b"\t")[0] == b"10.1/d"
        else:
            assert after[:-1] == before[:-1]
            old = before[-1].split(b"\t")
            new = after[-1].split(b"\t")
            if name == "item-attributions.tsv.gz":
                assert new[:-4] == old[:-4]
                assert new[-4:] == [b"10.1/d", b"publisher DOI", receipt["source_sha256"].encode(), b"10.1/d"]
                assert old[-4:] == [b""] * 4
            else:
                assert old[4] == b""
                assert new[4] == b"10.1/d"
                assert new[:4] + new[5:] == old[:4] + old[5:]


@pytest.mark.parametrize(("old", "new", "reason"), [
    (b"registered_attribution_role", b"unrecognised_role", "incomplete or misplaced"),
    (b"/4\t\t\t\t", b"/4\t\texisting note\t\t", "item registration disagrees"),
])
def test_malformed_second_input_is_rejected(tmp_path, old, new, reason):
    assert replay(tmp_path).returncode == 0
    path = tmp_path / "out/item-attributions.tsv.gz"
    source = gzip.decompress(path.read_bytes())
    assert source.count(old) == 1
    path.write_bytes(gzip.compress(source.replace(old, new)))
    result = second_registration(tmp_path)
    assert result.returncode and reason in result.stderr
    assert not (tmp_path / "next").exists()


def test_rejects_mixed_valid_registration_histories(tmp_path):
    alternative = tmp_path / "alternative"
    alternative.mkdir()
    assert replay(tmp_path).returncode == 0
    assert replay(alternative, article_doi="10.1/other").returncode == 0
    work = Path("out/work-keys.tsv.gz")
    (tmp_path / work).write_bytes((alternative / work).read_bytes())
    result = second_registration(tmp_path)
    assert result.returncode and "item registration disagrees" in result.stderr
    assert not (tmp_path / "next").exists()


@pytest.mark.parametrize(("table", "row", "column", "value", "reason"), [
    ("work-keys", 3, "registered_bibliography_items", "3", "counts disagree"),
    ("work-keys", 3, "registered_bibliography_items", "", "invalid inherited registration"),
    ("work-keys", 3, "registered_article_pmid", "99", "item registration disagrees"),
    ("work-keys", 3, "registered_attribution_role", "another role", "item registration disagrees"),
    ("work-keys", 3, "registered_source_sha256", "bad", "invalid inherited registration"),
    ("item-attributions", 1, "registered_source_sha256", "0" * 64, "item registration disagrees"),
    ("item-attributions", 1, "native_role", "another role", "item registration disagrees"),
    ("item-attributions", 1, "effective_doi_after_registration", "10.1/a", "item registration disagrees"),
    ("item-attributions", 1, "effective_doi_after_three_acta", "10.1/a", "item registration disagrees"),
    ("item-attributions", 3, "effective_doi_after_registration", "", "legacy effective DOI changed"),
    ("item-attributions", 5, "effective_doi_after_three_acta", "10.1/b", "legacy effective DOI changed"),
])
def test_rejects_inconsistent_inherited_field(tmp_path, table, row, column, value, reason):
    assert replay(tmp_path).returncode == 0
    path = tmp_path / "out" / (table + ".tsv.gz")
    rows = [line.split("\t") for line in gzip.decompress(path.read_bytes()).decode().splitlines()]
    rows[row][rows[0].index(column)] = value
    path.write_bytes(gzip.compress(("\n".join("\t".join(cells) for cells in rows) + "\n").encode()))
    result = second_registration(tmp_path)
    assert result.returncode and reason in result.stderr
    assert not (tmp_path / "next").exists()


@pytest.mark.parametrize(("pmid", "index", "reason"), [
    ("13", 4, "incomplete inherited registration"),
    ("10", 1, "PMID already registered"),
])
def test_rejects_partial_multi_item_predecessor(tmp_path, pmid, index, reason):
    assert replay(tmp_path, pilot=True).returncode == 0
    result = second_registration(tmp_path, pmid, index)
    assert result.returncode and reason in result.stderr
    assert not (tmp_path / "next").exists()


def test_inherited_registered_pmid_may_have_an_already_assigned_legacy_sibling(tmp_path):
    assert replay(tmp_path, "assigned sibling").returncode == 0
    result = second_registration(tmp_path)
    assert result.returncode == 0, result.stderr
    path = Path("item-attributions.tsv.gz")
    before = gzip.decompress((tmp_path / "out" / path).read_bytes()).splitlines()
    after = gzip.decompress((tmp_path / "next" / path).read_bytes()).splitlines()
    assert before[3] == after[3]
    assert after[3].split(b"\t")[-4:] == [b"", b"", b"", b"10.1/a"]
