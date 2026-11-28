# Typed phase assembly: offline validation

This is the historical separate-component result. The later combined candidate
and executing-source repair have their own
[validation scope](science-source-binding-20261128.md); results below are not
claims about that repaired successor.

The separately staged phase assembler passed **1,911 complete tests in 306.94
seconds**, exit 0, with empty stderr. Its 16 focused tests passed in 27.55 seconds.
All 16 pinned CLAW contracts, maintained CI lint (`src/edgemech`, `tests`,
`scripts/adhoc`) and isolated offline wheel/source builds passed. Source/test
hashes and exact command receipts are in the
[provenance record](../../scripts/adhoc/provenance/science-phase-20261128/assembly.json).
This suite belongs to the phase candidate, separate from the initial-builder and
fresh36 candidates. Fixtures/TMPDIR stayed in owned durable staging outside this
worktree; the complete suite's pytest cache was there as well.

The focused fixtures replay real native ten-case authored seals, original
readiness lineage and a deterministic comparison. Git cleanliness and original
runtime/process observations are explicitly synthetic fixtures. Successful
assembly replays the new native version-2 plan, keeps the original scientific
manifest distinct and preserves all original input bytes. Regressions reject
missing readiness, original-file overrides, swapped reviewers, exposed private
identity inputs, runtime changes, manifest substitution, overlapping clones,
changed input bytes and reused ignored sessions. Concurrent writers produce one
exclusive winner; injected failure retains its partial attempt. Duplicate JSON
keys and FIFO inputs are refused.

The first attempt had 12 passes and four failures. Findings were recorded and
the exact attempted code/tests retained privately before correction. Two failures
came from the new test using a different rounds module than the inherited
synthetic-baseline fixture. One test changed the original manifest while expecting
the later result-member error; one expected a later FIFO error despite earlier
safe-path refusal. Only test setup/expectations changed. Production hash, path and
readiness guards remained unchanged. A fresh pytest process passed all 16 tests.

That passing focused invocation also had one cache-path warning: a mistaken
argument pointed outside the owned staging root and the sandbox refused its
cache write. The warning/result remain preserved; the required complete suite
used the corrected owned path. A broader `ruff check .` failed on two existing
E741 diagnostics in unchanged legacy `scripts/validate_id_label_correspondence.py`.
The configured CI lint scope passed separately. Neither result is relabeled.

The build snapshot binds final helper/test bytes before this explanatory
documentation delta. All seven canonical pairs from actual base
`d878dd61a27bc703157e08ad6474f71bde91d2d6` remain unchanged; an ignored-inclusive
scan found their fourteen files. No live package, invocation, worker, canonical
review or scientific score was created. Original packages, seals, thresholds,
all 694 unobserved candidates, A/B limits and production zero remain unchanged.

Independent source/privacy/preservation review, common runtime integration,
concrete final authoring/citation/finalizer configuration and later actual-clone
readiness remain distinct gates. This is not a successful scientific phase or
an authorization to merge, release or perform another SAVE.
