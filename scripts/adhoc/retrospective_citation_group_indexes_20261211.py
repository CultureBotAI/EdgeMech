"""Append a retrospective group to the two verified citation indexes, EdgeMech #321.

2026-12-11. Read the sealed predecessor members, validated ordinary entries and
both physical enrollments. Reopen the indexed reports and return new index bytes
and role summaries to the caller. This module does not publish files.
"""

import json
import os
import re
from pathlib import Path

from append_bibliographic_census_case_20261211 import authored_enrollment as read_authored
from append_task104_citation_indexes_20261211 import indexed, read_tsv, require
from append_task105_citation_indexes_20261211 import physical_roles
from append_task106_citation_indexes_20261211 import source_table
from join_task103_citation_reports_727_20261211 import compact_tsv, triple


def report_member(root, directory, name):
    path = Path(name)
    require(not path.is_absolute() and "\n" not in name and "\t" not in name, "Invalid relative report path")
    resolved = (directory / path).resolve()
    resolved.relative_to(root)
    return resolved


def group_indexes(root, out, previous_dir, previous, entries, exact_enrollment, authored_enrollment,
                  prior_count=744, prior_authored=253):
    """Return the five index members, full role summary and authored role summary."""
    root = root.resolve()
    out = out.resolve()
    out.relative_to(root)
    previous_dir = previous_dir.resolve()
    previous_dir.relative_to(root)
    prior = json.loads(previous[f"index-{prior_count}.json"])["originals"]
    require(entries and len(prior) == prior_count and
            compact_tsv(prior) == previous[f"index-{prior_count}.tsv"], "Previous index differs")
    size = prior_count + len(entries)
    authored_size = prior_authored + len(entries)
    rows = prior + entries
    physical = physical_roles(exact_enrollment, size=size)
    require({triple(row): row["census_role"] for row in rows} == physical, "Physical cohort or roles differ")

    reports = previous[f"reports-{prior_count}.sha256"]
    case_table = previous[f"case-index-{prior_authored}.tsv"]
    prior_relative = previous[f"resolved-{prior_authored}-relative.sha256"].decode().splitlines()
    require(len(reports.splitlines()) == prior_count and len(read_tsv(case_table)) == prior_authored
            and len(prior_relative) == prior_authored and reports.endswith(b"\n") and case_table.endswith(b"\n"),
            "Previous index member count or line ending differs")
    report_lines, case_lines, relative = [], [], []
    for line in prior_relative:
        sha, name = line.split("  ", 1)
        resolved = report_member(root, previous_dir, name)
        relative.append(f"{sha}  {os.path.relpath(resolved, out)}\n")
    for entry in entries:
        ordinal, occurrence, row_sha = triple(entry)
        path, sha = entry["report_path"], entry["report_sha256"]
        resolved = report_member(root, root, path)
        basename = f"case-{ordinal}.json"
        require(Path(path).parts[-2:] == ("lookups", basename) and entry["census_role"] == "authored",
                "Expected a new ordinary authored lookup for the original")
        label = entry["historical_task"]
        if type(label) is int:
            label = f"Task{label}"
        require(isinstance(label, str) and (label == "historical_ordinary" or re.fullmatch(r"Task[1-9][0-9]*", label)),
                "Historical task label differs")
        report_lines.append(f"{sha}  {path}\n")
        case_lines.append(f"{ordinal}\t{occurrence}\t{row_sha}\t{label}\t{basename}\t{sha}\n")
        relative.append(f"{sha}  {os.path.relpath(resolved, out)}\n")

    reports += "".join(report_lines).encode()
    case_table += "".join(case_lines).encode()
    relative = "".join(relative).encode()
    auth_rows = read_tsv(case_table)
    expected_auth = read_authored(authored_enrollment, authored_size)
    physical_auth = {tuple(map(str, ident)) for ident, role in physical.items()
                     if role in {"authored", "authored_and_historical"}}
    require(len(auth_rows) == authored_size and expected_auth == physical_auth ==
            {tuple(map(str, triple(row))) for row in auth_rows}, "Authored cohort differs")
    for row in prior:
        report_member(root, root, row["report_path"])
    whole = indexed(root, rows, reports, "report_path", "report_sha256")
    authored = indexed(out, auth_rows, relative, None, "sha256")
    sources = previous[f"sources-{prior_count}.tsv"]
    for count, entry in enumerate(entries, prior_count + 1):
        sources = source_table(sources, rows[:count], added_source=entry["primary_knowledge_source"])
    return {
        f"index-{size}.tsv": compact_tsv(rows),
        f"reports-{size}.sha256": reports,
        f"case-index-{authored_size}.tsv": case_table,
        f"resolved-{authored_size}-relative.sha256": relative,
        f"sources-{size}.tsv": sources,
    }, whole, authored
