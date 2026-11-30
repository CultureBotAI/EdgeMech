# Original caller post-replay runtime repair

Issues #220 and #228, 2026-11-30. This successor addresses
ORIGINAL-CALLER-POST-REPLAY-RUNTIME-001. The original frozen reviewer clones,
package, operational receipts, canonical pairs and thresholds remain unchanged.

The first caller plan passed, but the separately reviewed invocation-preparation
attempt refused before reserving its private attempt or writing an invocation.
Its final pre-entry distribution hash differed. The failed exit1 receipt is
`b4f8c8b4f2bdd804939fa6b1df665f1c77773579980c65379aad7b3da92c914c`;
empty stdout and the original1620-byte stderr remain private. No invocation,
prompt, reviewer session or scientific save was created. The executed source
`d6e8d994` and test `9810f60b` bytes are preserved privately and in the published
parent commit. This operation is not retried or restamped.

The unchanged package verifier lazily imports the original blinded-view adapter
through the versioned view modules. That adapter prepends the source directory,
separately from the round module's earlier prepend. The first caller normalized
only the round import and recorded runtime before package replay. Its final
pre-entry guard correctly caught the later change; the read-only plan lacked
a corresponding ending check.

The repaired caller requires six exact original module pins, including all three
view adapters. It loads those original dependencies explicitly and verifies
their origins and bytes. Each of the two known single-prepend operations has a
separate exact before/after check. It removes only the introduced first entry,
preserving the full original ordered path and its existing source entry.
The two version adapters must cause no additional path change. It never
deduplicates the path or filters installed distribution records.

After the unchanged package, receipt and scientific-context checks, the caller
now rechecks the exact path and every original runtime field before emitting
a plan. The existing pre-entry and ending guards remain. A changed runtime,
unexpected path effect, wrong origin, occupied destination or differing owner
must still refuse. The external caller remains separately reviewed coordinator
source; it is not added to the original execution inventory.

The new tests use the actual original versioned-view import and reviewer-view
validator in a fresh synthetic process. They also reject unexpected view import
effects and post-replay path/runtime changes before any output. The first focused
run retained1failed/60passed: one negative fixture omitted its own sys import and
failed before reaching its intended guard. Only that fixture was corrected.
The final focused run passed61 tests in51.58s with Ruff and empty stderr, receipt
`f69019de4bfc533dcc1518d8a972a51e3002d5b5d463b50bbe31a27ed1e12cae`.
The complete repaired suite passed 2,616 tests in 688.06s, exit 0, with empty
stderr. Receipt `64d6951fde874c96475ccd090c44749eaef2c527a5e3ccc126c8e09c1e00668a`
records completion at 2026-11-30T04:05:09.097370Z; stdout is
`ad64cfce6439e0c42de781e5b86f2fa7b22c13a89845b7d6789d591386524dfc`.
All lint and 16 contract checks passed. These runs bind the frozen code/tests;
the later final narrative edits do not imply another suite run.

Independent source/test review passed 55 tests in 54.18s. Three regressions
against the preserved pre-fix helper failed in a fresh pytest process in 5.76s:
the real copied view replay reproduced the distribution mismatch, while the
post-replay path and runtime mutations exposed missing refusals. Report
`f4b77b9f6d1264ea31a46719e19d6821ffd70d9b4537fe027c21e3d0fe53d8c1`
accepts this bounded source repair. This is an offline mechanism demonstration,
not a complete before/after runtime trace of the failed live process.

Offline wheel and sdist builds passed, receipt
`a8a82406c3afe88defce27b426c92240cd553016ac49530de6418fe95aa9897f`.
Snapshot `20db6ef887044d15c876147d341579e45f33badd4b5277ea352d95b9b3653f58`
contains the exact successor code/tests. It uses index-listed working bytes,
excludes the two then-untracked narrative/provenance companions and predates
the final NEXT_TASKS/prose edits. It is not a build of the whole final five-file
candidate. The companion JSON binds the exact receipts, artifacts and private
native-source archive; it publishes no operational paths or native identities.

The parent's earlier2609-test local suite and2620-test hosted integration suite
predate this repair. Hosted CI tested merge commit
`d267eba178c0aadfb48991790d3572d6166758a7`, tree
`39c78f48f216425de7dd1514ee9994cc77d3d272`, with parents
`2b22c6f33f474ce9b44afd308623ad735e50926a` and
`9aa19719f9f99714308a45dba01bc468448867c0`.
That integration tree differs from the reviewed parent branch tree; it includes
the base's additional adapter tests. No result is silently reassigned to this
successor.

Future use requires the reviewed successor publication and exact-head readback,
a new six-source private request, a fresh read-only plan with ending bindings,
and review of its exact digest before one original operation. Old three-source
requests and the failed attempt remain evidence. Partial outputs must be inspected,
never overwritten or retried. No new canary, provider request, production,
calibration, A/B freeze, merge or release is granted by this repair.
