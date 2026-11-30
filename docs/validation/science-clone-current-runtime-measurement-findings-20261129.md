# Current-runtime measurement findings

Purpose: #220/#228/#206; 2026-11-29 UTC. Filed before repairing the initial unexecuted-live candidate. The first25 offline tests passed; no live measurement was performed.

## COORD-MEASUREMENT-ORIGINAL-BINDING-001 — original failed-probe anchor

The initial request pins the old plan/failure and the five successful receipts through the failure record. The failed probe is excluded from that completed-step list, so its receipt lacks an explicit upstream hash anchor. Capturing its current bytes in a proposed plan does not prove they are the retained historical bytes. Require a separate exact original-probe receipt binding to its fixed locator before preparing a measurement.

## COORD-MEASUREMENT-INVOCATION-BINDING-002 — invocation/receipt agreement

The initial reader checks that invocation JSON parses but does not compare its stable argv/cwd/start/environment/name fields with its terminal receipt. A valid changed invocation could be absorbed into a new plan. Require the initial null-exit/not-started envelope and exact stable-field equality to the terminal receipt. Preserve original bytes on refusal.

The initial tracked source/tests are retained in private snapshot science-runtime-measurement-initial-16; the negative-control source/tests are retained in science-runtime-measurement-prefix-17. A fresh pre-fix pytest process produced two meaningful DID-NOT-RAISE failures (25deselected,3.93s), receipt SHA2560cf0424732cf7f60685dbfb84ac668c92ebd966ff499d34dce75dc3213b0ea31. The successor adds the mandatory original probe pin and initial-invocation/terminal-receipt equality. The final32 focused tests,2555 full tests and32 independent focused tests passed; independent exact source/test/privacy review found no blocker. Final publication/plan execution gates remain separate, and no actual measurement has run.

## COORD-MEASUREMENT-LINT-003 — import formatting

The initial lint invocation recorded one unused test import and import grouping. Retain that exit1 receipt; remove the unused import and normalize grouping after the negative-control evidence. This is a test-source formatting correction, not runtime acceptance.

All actual setup failure/plan/streams and frozen scientific inputs remain unchanged. No source or test result authorizes live measurement, intake, launch or science.

## COORD-MEASUREMENT-TEST-PLACEMENT-004 — authoring placement

Before fixing: the added post-reservation regression was inserted inside the preceding success-test body, moving its trailing assertions into the new test. Lint02 detected unused/undefined locals. Preserve focused02/lint02 and snapshot science-runtime-measurement-intermediate-18; relocate the assertions to their original success test, keeping the new boundary regression separate. No source-runtime fix or live operation is implied by this test-authoring correction.
