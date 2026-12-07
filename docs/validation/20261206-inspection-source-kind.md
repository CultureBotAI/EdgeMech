# Inspection source-kind preservation

Issues: #220, #228, #267. Finding: `EDGE-FIRST43-INSPECTION-SOURCE-KIND-001`.

The inspection adapter validated the catalog's `source_kind` against the trusted caller classification, then omitted that field from its returned context. The source-association consumer requires the same classification, so valid context-only output could fail at their composition boundary.

The correction returns the already validated `source_kind`. It leaves the consumer, classification checks, context-only scope, proof eligibility, and scientific assessments unchanged. The regression uses synthetic inputs and composes the real emitter with the real consumer. It checks successful context mapping plus rejection of a mismatched or missing emitted classification and a catalog/caller mismatch.

The independently reviewed private contrast reproduced one positive-case failure on the original emitter and passed all four cases with the correction. This source change does not admit a frozen runtime, retry a historical operation, or confer scientific approval.

Validation completed on the unchanged candidate:

- The final complete suite passed: 4,040 tests and 52 subtests, with one skip and no failures or errors.
- Focused source tests passed (163 tests); lint and pinned contract checks passed.
- The execution-inventory regression passed before the full suite. The clean validation checkout retained the exact candidate and all 126 tracked test files and four configuration files (130 named inputs); fixture and scratch files used the maintained `.temp/fulltext/` boundary.
- Offline packaging produced an sdist and wheel whose source/test members were verified. The packaging wrapper exited 1 during post-build member selection, and the child numeric exit was not recorded; artifact verification does not replace that missing exit evidence.

Earlier validation attempts remain recorded: one unrecovered terminal, one fixture-location refusal, and one execution-inventory symlink refusal. The final run changed neither source nor validation guards and did not promote a frozen runtime or retry any scientific operation.
