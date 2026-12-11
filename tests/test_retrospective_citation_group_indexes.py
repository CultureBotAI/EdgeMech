"""Exercise grouped citation membership, report readback and rebased paths, 2026-12-11."""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from retrospective_citation_group_indexes_20261211 import compact_tsv, group_indexes, read_tsv


def cohort(root):
    prior_dir, out = root / "previous", root / "new"
    prior_dir.mkdir()
    (out / "lookups").mkdir(parents=True)
    rows = []
    specifications = [(1, "authored", "infores:first"), (2, "historical_only", "infores:second"),
                      (3, "authored", "infores:second"), (4, "authored", "infores:first")]
    for n, role, source in specifications:
        ident = dict(ordinal=n, occurrence_id=f"case-{n}", row_sha256=f"{n:064x}")
        report = {**ident, "raw_mentions": [{"role": "reference_doi", "normalized_doi": f"10.9999/{n}"}]}
        path = (prior_dir if n <= 2 else out / "lookups") / f"case-{n}.json"
        data = json.dumps(report).encode()
        path.write_bytes(data)
        rows.append({**ident, "primary_knowledge_source": source, "census_role": role, "report_group": "example",
                     "record_resolution": "example", "report_path": str(path.relative_to(root)),
                     "report_sha256": hashlib.sha256(data).hexdigest()})
    rows[2]["historical_task"] = "Task86"
    rows[3]["historical_task"] = 90

    def triple_text(r):
        return f"{r['ordinal']}\t{r['occurrence_id']}\t{r['row_sha256']}"

    exact = "".join(f"{triple_text(r)}\t{r['census_role']}\n" for r in rows).encode()
    authored = "".join(triple_text(r) + "\n" for r in rows if r["census_role"] == "authored").encode()
    sources = ["primary_knowledge_source\teligible\tauthored\thistorical\tauthored_and_historical"
               "\tpublic_report_only\tdocumented_or_reported\toutside_documented_or_reported",
               "infores:first\t10\t1\t0\t0\t0\t1\t9", "infores:second\t10\t0\t1\t0\t0\t1\t9"]
    sources.extend(f"other-{i}\t0\t0\t0\t0\t0\t0\t0" for i in range(29))
    first_sha = rows[0]["report_sha256"]
    previous = {
        "index-2.json": json.dumps({"originals": rows[:2]}).encode(),
        "index-2.tsv": compact_tsv(rows[:2]),
        "reports-2.sha256": "".join(f"{r['report_sha256']}  {r['report_path']}\n" for r in rows[:2]).encode(),
        "case-index-1.tsv": ("ordinal\toccurrence_id\trow_sha256\tpath_base\tpath\tsha256\n"
                             f"{triple_text(rows[0])}\tTask5\tcase-1.json\t{first_sha}\n").encode(),
        "resolved-1-relative.sha256": f"{first_sha}  case-1.json\n".encode(),
        "sources-2.tsv": ("\n".join(sources) + "\n").encode()}
    return dict(root=root, previous_dir=prior_dir, out=out, previous=previous, entries=rows[2:],
                exact_enrollment=exact, authored_enrollment=authored, prior_count=2, prior_authored=1)


def test_group_appends_prefixes_rebases_paths_and_recounts_sources(tmp_path):
    args = cohort(tmp_path)
    products, whole, authored = group_indexes(**args)
    for old, new in [("index-2.tsv", "index-4.tsv"), ("case-index-1.tsv", "case-index-3.tsv"),
                     ("reports-2.sha256", "reports-4.sha256")]:
        assert products[new].startswith(args["previous"][old])
    cases = read_tsv(products["case-index-3.tsv"])
    assert [r["path_base"] for r in cases] == ["Task5", "Task86", "Task90"]
    assert [line.split("  ", 1)[1] for line in products["resolved-3-relative.sha256"].decode().splitlines()] == [
        os.path.relpath(args["previous_dir"] / "case-1.json", args["out"]), "lookups/case-3.json", "lookups/case-4.json"]
    assert whole["raw_mention_incidences"] == {"reference_doi": 4}
    assert authored["raw_mention_incidences"] == {"reference_doi": 3}
    counts = read_tsv(products["sources-4.tsv"])
    assert [(r["authored"], r["historical"], r["outside_documented_or_reported"]) for r in counts[:2]] == [
        ("2", "0", "8"), ("1", "1", "8")]


def test_historical_original_without_documented_task_uses_neutral_label(tmp_path):
    args = cohort(tmp_path)
    args["entries"][0]["historical_task"] = "historical_ordinary"
    outputs, _, _ = group_indexes(**args)
    rows = read_tsv(outputs["case-index-3.tsv"])
    assert [r["path_base"] for r in rows] == ["Task5", "historical_ordinary", "Task90"]
    args["entries"][0]["historical_task"] = "historical_unknown"
    with pytest.raises(ValueError, match="Historical task label"):
        group_indexes(**args)


@pytest.mark.parametrize("affected", ["physical_role", "authored_triple", "old_report", "new_report",
                                      "old_prefix", "relative_substitution", "new_lookup_name"])
def test_group_rejects_inconsistent_enrollments_or_report_bytes(tmp_path, affected):
    args = cohort(tmp_path)
    prior = args["previous"]
    if affected == "physical_role":
        args["exact_enrollment"] = args["exact_enrollment"].replace(b"historical_only", b"reported_only")
    elif affected == "authored_triple":
        args["authored_enrollment"] = args["authored_enrollment"].replace(b"case-3", b"case-5")
    elif affected == "old_report":
        (args["previous_dir"] / "case-2.json").write_bytes(b"changed")
    elif affected == "new_report":
        (args["out"] / "lookups" / "case-4.json").write_bytes(b"changed")
    elif affected == "old_prefix":
        prior["index-2.tsv"] += b"unexpected\n"
    elif affected == "relative_substitution":
        prior["resolved-1-relative.sha256"] = prior["resolved-1-relative.sha256"].replace(b"case-1.json", b"case-2.json")
    else:
        args["entries"][0]["report_path"] = args["entries"][1]["report_path"]
    with pytest.raises(ValueError):
        group_indexes(**args)
