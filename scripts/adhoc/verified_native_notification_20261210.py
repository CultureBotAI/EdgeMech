"""Bind a later Task 47 coordinator-exit notification to the earlier native final and index.

Inputs are two authenticated private observer documents and one enrolled original's prior
disposition. Output retains the independent cutoff and the later attributed exit, 2026-12-10.
"""

import re
from datetime import datetime
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as core
from verified_native_table_20261210 import checked_value

CLOCK = r"\d{2}:\d{2}:\d{2}\.\d{3}"
TIME = r"\d{4}-\d\d-\d\dT\d{2}:\d{2}:\d{2}Z"
OUTER_HEADER = "| Case | Root caller session | Root terminal tool | Actual outer result | Final stdout |"
INDEX_HEADER = "| Case | Native start UTC | Native completion UTC | Source/artifact | Observed process | Root outer handle |"


def table_rows(text, header, pattern, enrolled, label):
    source = text.splitlines()
    positions = [i for i, line in enumerate(source) if line.lstrip().startswith("|")]
    core.require(positions and positions == list(range(positions[0], positions[-1] + 1)), "Expected one " + label + " table")
    lines = [source[i].strip() for i in positions]
    separator = "|---" * (header.count("|") - 1) + "|"
    checked_value(lines[:2], [header, separator], label + " header")
    content = lines[2:]
    checked_value(len(content), 4, label + " row count")
    by_ordinal = {}
    for line in content:
        identity = re.match(r"^\|(\d+)\|", line)
        core.require(identity, "Missing original in " + label)
        original = int(identity[1])
        core.require(original not in by_ordinal, "Repeated original in " + label)
        by_ordinal[original] = line
    checked_value(set(by_ordinal), set(enrolled), label + " enrolled roster")
    checked = {}
    for original, line in by_ordinal.items():
        match = re.fullmatch(pattern, line)
        core.require(match, "Invalid status or fields in " + label)
        checked[original] = match.groups()
    return checked


def verify(refs, index, addendum, original, earlier, enrolled):
    final = earlier["independent_final"]
    final_name = Path(final["path"]).name
    index_name = Path(refs["index"]["path"]).name
    index_match = re.findall(r"The prior index ([\w.-]+) remains SHA([0-9a-f]{64})\.", addendum)
    checked_value(index_match, [(index_name, refs["index"]["sha256"])], "outer addendum predecessor")
    rows = re.findall(r"(?m)^- ([\w.-]+\.md) ([0-9a-f]{64})\.$", addendum)
    checked_value(len(rows), 4, "previous report table size")
    core.require(len(dict(rows)) == 4 and dict(rows).get(final_name) == final["sha256"], "Wrong original final")
    handle, tool = table_rows(addendum, OUTER_HEADER, r"\|\d+\|(\d+)\|([0-9a-f]{6})\|exit0\|empty\|",
                              enrolled, "reported exits")[original]
    start, end, process, observed_handle = table_rows(
        index, INDEX_HEADER, rf"\|\d+\|({CLOCK})\|({CLOCK})\|PASS\|(PASS at observed scope|HOLD: prohibited inline verifier)\|(\d+)\|",
        enrolled, "native index")[original]
    checked_value(observed_handle, handle, "index and later caller")
    expected_process = "HOLD" if process.startswith("HOLD:") else "PASS"
    checked_value(earlier["observer_scope"]["process_status"], expected_process, "indexed process disposition")
    checked_value(int(handle), earlier["observer_scope"]["outer_handle"], "independent and later caller")
    checked_value(earlier["observer_scope"]["outer_status"], "pending_at_independent_cutoff", "original outer cutoff")
    terminal = earlier["native_task_complete_utc"]
    date, time = terminal.split("T")
    checked_value(end + "Z", time, "original native and index terminal")
    core.require(start <= end, "Inverted native interval in index")
    prefix = str(original)[:3]
    sequence = re.findall(r"already independently verified:([^\n]+?Z)\. They do not replace", addendum)
    checked_value(len(sequence), 1, "unique later native terminal list")
    clocks = re.findall(rf"(?:^|,| and){prefix}({CLOCK}Z)(?=,| and|$)", sequence[0])
    checked_value(clocks, [time], "later addendum's separately named native terminal")
    observations = re.findall(rf"Reviewer receipt measured({TIME})\..*?Root places its observation after({TIME}); "
                              r"exact process end times and exact poll seconds were not measured\.", addendum)
    checked_value(len(observations), 1, "unique observer measurement and root observation bound")
    measured, after = observations[0]
    core.require(datetime.fromisoformat(terminal) < datetime.fromisoformat(after) < datetime.fromisoformat(measured)
                 and after.startswith(date), "Incorrect later observation ordering")
    return {"source": refs["addendum"], "pending_index": refs["index"], "indexed_native_process_scope": process,
            "handle": int(handle), "tool": tool, "exit_code": 0, "outer_stdout": "empty",
            "root_reported_observation_after_utc": after, "independent_receipt_measured_utc": measured,
            "exact_outer_finish_timestamp": None}
