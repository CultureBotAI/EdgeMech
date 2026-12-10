"""Bind Task 48's later caller table to the previously saved native and independent cutoffs.

Inputs are the authenticated Markdown index and original's private receipt bundle. The
output records a coordinator-attributed exit and its earlier native terminal, 2026-12-10.
"""

import re
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value

NAME = "INDEPENDENT-TASK48-SUCCESSOR02-FINAL-INDEX-AND-OUTER-ADDENDUM-02.md"
CALLS = ["Ordinal", "Root outer", "Root tool", "Observed result", "Independently read native task_complete UTC"]
HASHES = ["Review", "SHA256"]


def tables(source):
    blocks = []
    block = []
    for line in source.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            core.require(line.strip().endswith("|"), "Incomplete observer table row")
            block.append([cell.strip() for cell in line.strip()[1:-1].split("|")])
        elif block:
            blocks.append(block)
            block = []
    checked_value(len(blocks), 2, "observer tables")
    for rows, header in zip(blocks, (CALLS, HASHES), strict=True):
        checked_value(rows[:2], [header, ["---"] * len(header)], "observer table headings")
        core.require(all(len(row) == len(header) for row in rows[2:]), "Malformed observer table")
    return blocks[0][2:], blocks[1][2:]


def verify(source, refs, original, earlier, enrolled):
    calls, digests = tables(source)
    checked_value(len(calls), len(enrolled), "number of observed caller rows")
    checked_value({row[0] for row in calls}, {str(n) for n in enrolled}, "unique original caller rows")
    for _, handle, tool, outcome, clock in calls:
        core.require(re.fullmatch(r"[0-9]+", handle) and re.fullmatch("[0-9a-f]{6}", tool)
                     and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", clock),
                     "Malformed caller or native timestamp")
        checked_value(outcome, "exit0", "observed caller outcome")
    checked_value(len({r[1] for r in calls}), len(calls), "distinct caller handles")
    observed = next(row for row in calls if row[0] == str(original))
    _, handle, tool, _, clock = observed
    checked_value(clock, earlier["native_task_complete_utc"], "original and indexed native terminal")
    checked_value(int(handle), earlier["observer_scope"]["outer_handle"], "original and indexed outer handle")
    checked_value(earlier["observer_scope"]["outer_status"], "pending_at_independent_cutoff", "earlier caller cutoff")
    finals = {f"INDEPENDENT-TASK48-{n}-SUCCESSOR02-FINAL-01.md" for n in enrolled}
    required = finals | {
        "INDEPENDENT-TASK48-3109976-3118179-ACTUAL-SUCCESSOR02-STARTUP-01.md",
        "INDEPENDENT-TASK48-5986434-ACTUAL-SUCCESSOR02-STARTUP-01.md",
        "INDEPENDENT-TASK48-SCAFFOLD-SUCCESSOR-02-DELTA-REVIEW-01.md",
    }
    checked_value(len(digests), len(required), "named source count")
    checked_value({name for name, _ in digests}, required, "complete named observer roster")
    for name, digest in digests:
        core.require(re.fullmatch("[a-f0-9]{64}", digest), "Malformed observer SHA-256")
        if name in refs:
            checked_value(digest, refs[name]["sha256"], "indexed " + name)
    final = earlier["independent_final"]
    final_name = f"INDEPENDENT-TASK48-{original}-SUCCESSOR02-FINAL-01.md"
    checked_value(Path(final["path"]).name, final_name, "indexed original independent final")
    checked_value(dict(digests)[final_name], final["sha256"], "original final digest")
    core.require("These are attributed Root tool observations, not polls by this reviewer." in source and
                 "Exact outer finish timestamps were not supplied" in source, "Missing outer attribution")
    return {"source": refs[NAME], "ordinal": original, "handle": int(handle), "tool": tool,
            "exit_code": 0, "native_task_complete_utc": clock, "exact_outer_finish_timestamp": None,
            "observation_source": "Root tool observations reported to the independent reviewer"}
