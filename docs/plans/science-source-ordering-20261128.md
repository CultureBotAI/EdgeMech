# Stable source-plan ordering across Python processes

Issues #251/#220/#228, 2026-11-28. Fresh preflight over unchanged real inputs
found a changed file-row order before the first configuration write. Preserve
the original source/runtime and every plan/receipt. This isolated source branch
uses actual base `b6c30412c6709fd640b09708ffd785e4d5d9951c`; it is not a silent
change to the previous executing target or historical review.

The maintained compiler inserts a set union into a runtime dictionary before
appending those rows to a list. Make that insertion order deterministic while
retaining original input/case/evidence order and alias identity. Keep the exact
plan comparison; do not discard list order or exempt additional fields.

First reproduce the defect with complete synthetic native plans in fresh Python
processes under distinct hash seeds. Reuse the same frozen synthetic inputs and
compare every plan field except its measured planning timestamp. Only synthetic
Git metadata/baseline binding is replaced; real source, pins, cases and compiler
construction run. Preserve the failing pre-fix source and outputs before repair.

Then run focused tests, complete final suite, contracts, lint, offline build and
actual-base append-only preservation. Obtain independent source/regression/
privacy review and exact public-head readback. A subsequent runtime/input
transition needs its own exact reviewed plan; do not mutate the old target,
repeat a provider/census/canary or execute configuration/freeze/SAVE/scoring here.

Source/regression/privacy review passed on the exact compiler and tests. The
complete final suite passed2,054tests; independent focused validation passed91,
and the preserved pre-fix regression failed at its intended assertion. See the
[validation record](../validation/science-source-ordering-20261128.md). Final
publication readback and a separate prospective runtime/input transition remain.
