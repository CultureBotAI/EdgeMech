# Exact science-package intake validation

Date: 2026-11-29 UTC. References #220, #228 and #206.

The external transport helper reconstructs the hash-bound union of a frozen science manifest and its package outputs. It verifies committed files in an existing clone and copies only explicitly named private inputs to absent destinations. It preserves relative paths, evidence metadata, visibility, required modes and actual-base canonical files. It does not build or refresh the scientific package.

The reviewed source is `scripts/adhoc/stage_science_clone_intake_20261129.py`, SHA256 `473779993ab114e1279699fccaa9102c7fb1c203826f110b5de0cc37bff5ffa0`; its test file is SHA256 `f0c475b6af8d1172cb93f0b3579c0051c73c0ac070644c63a8cf7f7c2e9b89e8`. The isolated source branch is based on `b31688ce97454456d2afe2300774840340983a6f` (PR259), preserving every canonical file in that actual base. The helper remains outside the frozen scientific execution inventory.

| Check | Measured result |
| --- | --- |
| Repaired complete suite | 2,382 passed in481.85s, exit0, empty stderr |
| Coordinator focused checks | 85 passed in28.38s |
| Independent focused checks | 85 passed in30.64s |
| Pre-fix negative controls | 12 expected failures, one positive control passed,72 deselected in12.48s |
| Lint | Passed over source, tests and ad hoc scripts |
| Installed contracts | All16 verified against pinned CLAW |
| Offline build | Wheel and source distribution passed from the608-file code snapshot |
| Actual-base append-only check | Seven existing pairs validated; all14 base files preserved |
| Independent source/privacy review | PASS for the exact repaired source; no remaining source finding in scope |

The initial destination-inventory defect was filed and triaged before repair. The new tests were run against original helper `862bb485` in a fresh pytest process: all12 negative cases failed because the expected refusal did not occur. The valid-empty-parent case passed. Original synthetic completion records bind that executed helper, so the failures are neither import errors nor a retrospective reconstruction. Original source bytes, failed results and the predecessor's2,369-test pass remain private and unchanged.

The repaired helper enumerates the declared package on both source and destination. It rejects unlisted files, symlinks, FIFOs and extra directories before copying, repeats the check under the lease, and requires exact membership after copying. Valid empty expected parent directories remain allowed. Other regressions cover stale owner/index state, lock refusal/release, nonblocking regular reads, concurrent reservation, partial failures and atomic no-replace receipt publication. A failure after linking a completion marker can retain that marker; callers must preserve and inspect it, never retry or overwrite.

The private core dossier contains345 unique paths:175 committed members verified and170 private inputs, with167 destination leaves at0400 and three at0600. The synthetic positive fixture contains13 paths and11 private copies; no actual reviewer clone or real evidence transfer was performed for this validation. Supplemental historical references remain outside the copy allowlist. Private full bodies, operational identities, roots and command receipts are not published.

Independent Task47 review digest: `d591c97634ad351229e572f1fa32d153c6753e8c49b8e613467319c15250850a`. Full-suite receipt digest: `75b170500c16110d71d8913870819d2054f6f5f859f33b2cb6cc972646fac55d`. Additional source/result mappings are in the adjacent provenance JSON. This final documentation/provenance delta requires its own publication review; it changes no tested helper, test, scientific runtime or canonical bytes.

Provisioning execution controls, minimal supplemental readiness closure, concrete real invocation/data review and actual-clone runtime/readiness remain separate requirements. Source publication grants no scientific approval, calibration agreement, production coverage, merge or release. Boundary4's separate-distribution choice and the accepted historical verifier-return remain resolved in their original scopes; outerFAILED1/childUNKNOWN, all694 candidates, A/B/cutoff limits and scientific gates remain unchanged.
