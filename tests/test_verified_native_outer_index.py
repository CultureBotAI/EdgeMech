"""Offline tests of the original-to-independent observer joins for the nonblind census."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import verified_native_outer_index_20261210 as native  # noqa: E402


@pytest.mark.parametrize("headers", [("7:", "8:"), ("## 7", "## 8")])
@pytest.mark.parametrize(
    "change", ["genuine", "swap_turns", "swap_pairs", "duplicate_section", "duplicate_pair"]
)
def test_shared_startup_binds_named_original_to_single_pair(headers, change):
    ids = [f"0000000{i}-0000-0000-0000-000000000000" for i in range(1, 5)]
    s, t, other_s, other_t = ids
    a, b = (s, t), (other_s, other_t)
    if change == "swap_turns":
        a, b = (s, other_t), (other_s, t)
    elif change == "swap_pairs":
        a, b = b, a
    text = f"{headers[0]}\n- NativeUUID{a[0]}, turn{a[1]}.\n{headers[1]}\nActual UUID{b[0]}, turn{b[1]}."
    if change == "duplicate_section":
        text += f"\n{headers[0]}\nNative UUID{s}, turn{t}."
    elif change == "duplicate_pair":
        text = text.replace(headers[1], f"Native UUID{s}, turn{t}.\n" + headers[1])
    if change == "genuine":
        native.check_start_owner(text, 7, s, t)
        native.check_start_owner(text, 8, other_s, other_t)
    else:
        with pytest.raises(ValueError):
            native.check_start_owner(text, 7, s, t)


def test_single_case_start_requires_the_enrolled_original():
    s, t = "00000001-0000-0000-0000-000000000000", "00000002-0000-0000-0000-000000000000"
    text = (
        f"# Independent actual startup and acceptance: Task36 original7\nNative UUID{s}, turn{t}."
    )
    native.check_start_owner(text, 7, s, t)
    with pytest.raises(ValueError):
        native.check_start_owner(text, 8, s, t)


@pytest.mark.parametrize(
    "change", ["none", "wrong_file", "wrong_digest", "failed", "long_tool", "duplicate"]
)
def test_separate_outer_observation_matches_one_original_and_its_own_final(change):
    name = "FINAL-7.md"
    digest = "1" * 64
    line = f"| 7 | 2026-12-10T06:43:57.274Z | caller1777 exit0,085e11, approximate observation | {name} — {digest} |"
    if change == "wrong_file":
        line = line.replace(name, "FINAL-8.md")
    elif change == "wrong_digest":
        line = line.replace(digest, "2" * 64)
    elif change == "failed":
        line = line.replace("exit0", "exit1")
    elif change == "long_tool":
        line = line.replace("085e11", "085e11a")
    elif change == "duplicate":
        line += "\n" + line
    if change == "none":
        assert native.outer_disposition(line, 7, name, digest) == {
            "id": 1777,
            "exit_code": 0,
            "tool": "085e11",
            "task_complete_utc": "2026-12-10T06:43:57.274Z",
            "outer_observation": "approximate observation",
        }
    else:
        with pytest.raises(ValueError):
            native.outer_disposition(line, 7, name, digest)


@pytest.mark.parametrize("swap", [False, True])
def test_observed_clocks_bind_their_native_events(swap):
    day = "2026-12-10T"
    first, reopened = (
        ("06:01:10.111", "06:01:09.222") if not swap else ("06:01:09.222", "06:01:10.111")
    )
    final = (
        f"Actual acceptance clock06:01:02Z, reopened/validated/hashed{reopened} before first science{first}. "
        "Saved completion clock06:01:30Z."
    )
    args = (final, day + "06:01:02Z", day + "06:01:30Z", day + "06:01:50.789Z")
    if swap:
        with pytest.raises(ValueError):
            native.check_clocks(*args)
    else:
        assert native.check_clocks(*args) == (day + reopened + "Z", day + first + "Z")


@pytest.mark.parametrize(
    "caller", ["73161 exited0 in345d28", "73161 exited1 in345d28", "73161 exited0 in345d28f"]
)
def test_direct_caller_requires_its_explicit_terminal_status_and_full_tool(caller):
    final = (
        "Measured completion06:56:51Z, actual task_complete06:57:06.880Z. Root separately reports its sole caller"
        + caller
        + ";"
    )
    if caller == "73161 exited0 in345d28":
        observed = native.direct_outer(final, "2026-12-10")
        assert observed["id"] == 73161
        assert observed["task_complete_utc"] == "2026-12-10T06:57:06.880Z"
    else:
        with pytest.raises(ValueError):
            native.direct_outer(final, "2026-12-10")


@pytest.mark.parametrize("swap", [False, True])
def test_prospective_hashes_cannot_switch_roles(swap):
    a, b = "a" * 64, "b" * 64
    text = f"Prospective{b if swap else a} and actualstartup {a if swap else b}."
    cfg = {"prep": "caller.md", "start": "start.md"}
    refs = {"caller.md": {"sha256": a}, "start.md": {"sha256": b}}
    if swap:
        with pytest.raises(ValueError):
            native.check_prospective_sources(text, cfg, refs)
    else:
        native.check_prospective_sources(text, cfg, refs)
