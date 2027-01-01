"""Synthetic line-identity and multiplicity regressions for the #224 projection verifier."""

import csv
import hashlib
import io
import json
import runpy
from pathlib import Path

import pytest
from kg_microbe_curation.identity import occurrence_id

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/verify_release_predicate_rows_20261212.py"
MAIN = runpy.run_path(str(SCRIPT))["main"]
MEMBER = "merged-kg_edges.tsv"
HEADER = ("ordinal", "occurrence_id", "row_sha256", "subject", "predicate", "object",
          "primary_knowledge_source", "release_publications", "admitted_producer_lines")


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def case(tmp_path):
    common = ["strain", "uses", "substrate", "relation", "source", "observation", "manual"]
    pubs = "doi:example|strain:sample"
    raw = ("\t".join(common + [""] * 14 + [pubs] + [""] * 8) + "\n").encode()
    producer = ("\t".join(common + [""] * 3 + [pubs, "", ""]) + "\n").encode()
    member_sha = sha(b"synthetic member")
    manifest = json.dumps({"members": {MEMBER: {"rows": 20, "sha256": member_sha}}}).encode()
    (tmp_path / "manifest").write_bytes(manifest)
    digest = sha(raw)
    pairs = [[10, sha(producer)], [7, sha(producer)]]

    def identifier(number, row_digest):
        return occurrence_id(manifest_sha256=sha(manifest), member=MEMBER,
                             member_sha256=member_sha, row_number=number, row_sha256=row_digest)

    rows = [[str(i), identifier(i, digest), digest, *common[:3], common[4], pubs,
             json.dumps(pairs)] for i in (2, 1)]
    physical = b"3:" + raw + b"2:" + raw
    sources = b"10:" + producer + b"7:" + producer
    census = f"1\t{identifier(1, digest)}\t{digest}\tauthored\n".encode()

    def run(projected=None, release=physical, producers=sources, ledger=census, args=()):
        with (tmp_path / "projection").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream, delimiter="\t")
            writer.writerow(HEADER)
            writer.writerows(rows if projected is None else projected)
        (tmp_path / "physical").write_bytes(release)
        (tmp_path / "producer").write_bytes(producers)
        (tmp_path / "census").write_bytes(ledger)
        MAIN(["--projection", str(tmp_path / "projection"), "--physical", str(tmp_path / "physical"),
              "--producer", str(tmp_path / "producer"), "--census", str(tmp_path / "census"),
              "--release-manifest", str(tmp_path / "manifest"), "--census-sha256", sha(ledger),
              "--expected-originals", "2", "--source", "source", "--predicate", "uses", *args])

    return run, rows, physical, sources, census, identifier


def test_identical_original_bytes_and_multiple_producer_lines(case, capsys):
    run, rows, *_ = case
    run()
    output = list(csv.DictReader(io.StringIO(capsys.readouterr().out), delimiter="\t"))
    assert [(r["ordinal"], r["producer_line"], r["prior_census"]) for r in output] == [
        ("1", "7", "authored"), ("1", "10", "authored"),
        ("2", "7", "outside_dated_1"), ("2", "10", "outside_dated_1"),
    ]
    assert output[0]["release_line"] == "2"
    assert output[0]["release_line_sha256"] == rows[1][2] == rows[0][2]
    assert output[0]["occurrence_id"] != output[-1]["occurrence_id"]
    assert output[0]["producer_line_sha256"] == json.loads(rows[0][-1])[1][1]


def test_pilot_and_census_conflicts(case, capsys):
    run, rows, physical, _, census, identifier = case
    line = physical.splitlines(keepends=True)[1]
    run(projected=rows[1:], release=line, args=["--expected-originals", "1", "--ordinal", "1"])
    assert len(capsys.readouterr().out.splitlines()) == 3
    other = sha(b"different\n")
    conflict = f"1\t{identifier(1, other)}\t{other}\tauthored\n".encode()
    for ledger, error in ((conflict, "Conflicting census triple"), (census * 2, "duplicate census")):
        with pytest.raises(SystemExit):
            run(ledger=ledger)
        captured = capsys.readouterr()
        assert not captured.out and error in captured.err


@pytest.mark.parametrize(("change", "error"), [
    ("wrong-line", "Physical row mismatch"), ("missing-lf", "LF-terminated"),
    ("extra-release", "Unconsumed physical"), ("duplicate-release", "duplicate physical"),
    ("extra-producer", "Incomplete matching producer"), ("duplicate-producer", "duplicate producer"),
    ("missing-producer", "Producer row mismatch"), ("wrong-ids", "Occurrence ID mismatch"),
    ("wrong-projection", "Projected fields differ"), ("repeat-ordinal", "duplicate projected"),
    ("repeat-binding", "duplicate producer line"), ("partial-binding", "Incomplete matching producer"),
    ("mixed-relation", "Producer row mismatch"), ("forged-census", "Census digest mismatch"),
])
def test_rejects_mismatches_before_emission(case, capsys, change, error):
    run, rows, physical, sources, _, _ = case
    args = []
    first_line = physical.splitlines(keepends=True)[0]
    first_producer = sources.splitlines(keepends=True)[0]
    if change == "wrong-line":
        physical = physical.replace(b"3:", b"4:", 1)
    elif change == "missing-lf":
        physical = physical.rstrip(b"\n")
    elif change == "extra-release":
        physical += first_line.replace(b"3:", b"4:", 1)
    elif change == "duplicate-release":
        physical += first_line
    elif change == "extra-producer":
        sources += first_producer.replace(b"10:", b"11:", 1)
    elif change == "duplicate-producer":
        sources += first_producer
    elif change == "missing-producer":
        sources = first_producer
    elif change == "wrong-ids":
        rows[0][1] = rows[1][1]
    elif change == "wrong-projection":
        rows[1][5] = "unrelated"
    elif change == "repeat-ordinal":
        rows.append(rows[0])
    elif change == "repeat-binding":
        rows[1][-1] = json.dumps(json.loads(rows[1][-1]) * 2)
    elif change == "partial-binding":
        rows[1][-1] = json.dumps(json.loads(rows[1][-1])[:1])
    elif change == "mixed-relation":
        sources = sources.replace(b"\trelation\t", b"\tother\t")
        raw = sources.splitlines(keepends=True)[0].partition(b":")[2]
        rows[0][-1] = json.dumps([[10, sha(raw)], [7, sha(raw)]])
    elif change == "forged-census":
        args.extend(["--census-sha256", sha(b"different census")])
    with pytest.raises(SystemExit):
        run(projected=rows, release=physical, producers=sources, args=args)
    captured = capsys.readouterr()
    assert not captured.out and error in captured.err
