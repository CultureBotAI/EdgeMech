# Saved Review comparison provenance — 2026-12-09

[`compare_saved_review_artifacts_20261209.py`](../../scripts/adhoc/compare_saved_review_artifacts_20261209.py)
provides maintained source for future comparisons of saved Review artifacts.
It compares the complete original JSON Review with the canonical YAML and the
single structured YAML block in Markdown, including all six assessments and
the declared source tuples. It separately checks that saved owner-state metadata
extends its supplied beforeimage by exactly the declared two-file pair while
preserving the other owner maps, protected metadata and raw-index binding.

Seven private input pins, an exact request pin and the executing source hash
bind each invocation. Inputs must be bounded, owned regular files with direct
paths; named inputs are rechecked before the result is written. The receipt is
created exclusively outside the recorded owner root. YAML aliases, duplicate
keys, unsafe tags and non-JSON values are refused. Comparison distinguishes
booleans from numbers, preserves list order and permits equivalent integer and
floating-point values. JSON mapping member order does not change pair semantics.

This implements the prospective source-provenance remedy for
[issue 228](https://github.com/CultureBotAI/EdgeMech/issues/228), with the
[issue 220](https://github.com/CultureBotAI/EdgeMech/issues/220) and
[issue 267](https://github.com/CultureBotAI/EdgeMech/issues/267) boundaries intact.
Earlier inline comparison commands, results and source beforeimages remain
private historical evidence. They were not replayed or retrospectively labeled
as executions of this maintained helper. A pre-use mapping-order defect was
recorded and corrected before execution, with the original bytes retained and
a positive reversed-member-order regression added.

| Maintained file | SHA256 |
| --- | --- |
| Comparer | `71fa663b896c05ff8144417acb56ddb235dce54da036eddb6641164d081e4cc3` |
| Synthetic tests | `706b29cb558b018a2c64ea06ed2ac84bbbddb47280b2b4fa645b5e9995ee286c` |

The tracked comparer passed 28 focused synthetic tests, all 16 pinned contract
checks and full-scope Ruff. Its complete suite passed 2,116 tests and 58 subtests
in 355.51 seconds, with exit 0 and empty stderr. Its separate offline sdist and
wheel build passed using the existing qualified backend without build isolation;
two byte-compilation warnings are retained. This earlier snapshot and suite
preceded the recorded-state projection filter and its test module.

The final combined candidate passed 2,133 tests and 120 subtests in 370.97 seconds,
with exit 0 and empty stderr. All 16 pinned contracts, full-scope Ruff and the
offline sdist/wheel build passed. The sdist contains the exact reviewed comparer,
projection filter and both test files; the two build warnings remain retained.
One required lint attempt failed on an extra blank line in the projection test;
its receipt and beforeimage were preserved before the one-line correction and
successful final checks. Earlier capture-helper hosted results remain separate
from these local results. Actual command receipts and streams remain private;
ordinary focused-test unittest text on stderr is preserved.

The helper does not validate a scientific conclusion, establish native dispatch
or successful termination, derive stage digests, check live executor freshness,
inventory a target tree, acquire sources or perform SAVE/CHECK. Its metadata
comparison cannot grant protocol admission, calibration or production credit.
Actual private requests and independent operation readback retain their separate
ownership and evidence requirements. No canonical files or published capture
helper bytes are changed by this source addition. Publication remains review-only;
no merge or scientific release is authorized.
