# Science-builder executing-source binding

Independent engineering review of the combined candidate found
`SCIENCE-TOOLING-SOURCE-ROOT-001`: the initial and phase builders could inspect a
clean checkout supplied with `--root` while executing helpers imported from a
different checkout. The finding was filed before correction. Its retained
pre-fix patch is `4312dcb654f02b92f550565b33d13a3cc6d22599deb3c6caae8ef8af4e63cdeb`.
The earlier 1,952-test suite and independent 57-test result belong to that
historical candidate; neither accepted this subsequently identified gap.

The successor requires the supplied root to match the executing builder. It
captures the loaded helper and EdgeMech module paths and source hashes at import,
checks those paths and bytes before planning or reserving output, and requires
the same hashes in the recorded execution inventory. Existing runtime rechecks
repeat the binding before final receipt publication. A different root, foreign
loaded consumer, changed source or missing inventory member fails closed. The
shared helper creates no files and makes no network request. This is a check for
a trusted cooperating process, not attestation against a hostile interpreter.

A fresh pre-fix process produced four expected failures and two positive-control
passes: both builders accepted a foreign owner or consumer at the actual mocked
CLI entry path. The repairs add those refusals and import-byte/inventory-drift
coverage while keeping the real native packet, manifest, seal and readiness
validators active in the synthetic fixtures.

Two intermediate focused runs each retained six failures and 57 passes. The
first copied synthetic source after readiness inventory capture; the second
corrected ordering but omitted those extra files from the original fixture
manifest. A two-control attempt then hit an explicitly duplicated implicit
calibration-helper entry. All attempts and source bytes remain private. The
fixture now includes extra source paths when freezing its original scientific
manifest, excludes the helper already added by freeze, and preserves the
production guards. Both phase positive controls subsequently passed.

That first repair candidate passed63focused tests in77.35s and1,958complete tests in
358.32s, both exit0. The complete run finished2026-11-28T15:20:35.647219Z with
empty stderr. Maintained CI lint, all16contracts, offline wheel/source builds
and native actual-base append-only/readback of seven canonical pairs passed.
All seven code/test hashes matched before and after the suite; the retained
build snapshot binds those same bytes. Fixtures, TMPDIR and caches remained in
durable staging outside the tested repository. These are offline engineering
results, not actual-clone or scientific canary evidence.

Exact results and source pins are recorded in
[the public provenance](../../scripts/adhoc/provenance/science-source-binding-20261128/repair.json).
Independent review then filed `SCIENCE-TOOLING-TRANSITIVE-SOURCE-002`: the phase
validator lazily loads its seal and pair-replay helpers, which were absent from
the captured source set. Coordinator closure inspection identified the same
gap in the phase's three projection helpers. The initial builder already binds
that projection chain. The first repair's source and results remain historical;
its independent review requested changes despite63focused tests passing.

The phase successor explicitly loads and binds all five local dependencies
before capturing source pins or reading phase inputs. Two fresh pre-fix
processes reproduced five missing refusals at the actual mocked CLI entry;
the retained same-root native control passed. No production guard was removed.
Installed shared contracts retain their separate pinned-runtime checks.
Successor results are recorded in the
[transitive repair provenance](../../scripts/adhoc/provenance/science-transitive-source-20261128/repair.json).
The final successor passed68focused tests in91.57s and1,963complete tests in
365.72s, exit0. The focused invocation retained one refused optional-cache write;
its fixtures/TMPDIR were correct. The complete suite used the corrected owned
cache path and ended2026-11-28T15:48:38.905839Z with empty stderr. All seven
code/test pins stayed unchanged. Maintained lint,16contracts, offline builds and
native append-only/readback of all seven actual-base pairs passed. These results
remain engineering evidence; no actual package or scientific execution occurred.
Exact successor source/privacy/preservation review is required before publication,
followed by exact public-head review. All command paths,
operational identities and retained
bodies remain private. No live scientific package, readiness, SAVE, scoring or
merge is authorized by this repair. The seven canonical pairs from the actual
comparison base, original evidence, thresholds, twenty initial slots, ten
separate final drafts, all694 and production0 remain protected.
