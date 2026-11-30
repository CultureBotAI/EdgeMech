# Frozen science-clone provisioning validation

Date:2026-11-29 UTC. References #220, #228 and #206.

This page preserves validation of the initial published helper3608e1f1.
The subsequent actual setup failed at its final runtime probe; its result and
the offline successor are documented in the
[plan-order repair](science-clone-provisioning-plan-order-20261129.md).
The counts below are historical precursor coverage, not successor validation.

The external helper prepares an exact clone/setup plan from explicit source, owner, tool and output bindings. Actual execution reserves an absent attempt/destination under a short context-managed metadata lease, releases it for network/install/probe steps, and retains complete private command evidence. It repeats the guards before each step and uses the clone's own interpreter for a setup-only probe. It does not change the frozen scientific package or launch a reviewer.

Source: `scripts/adhoc/provision_science_clone_runtime_20261129.py`, SHA256 `3608e1f1d36861632d0a87095a5ff6906f346c6f0315890376e8032022ab0a35`. Tests: SHA256 `b00493dc7f9a660cc3ad1e341ca5fa61316d566fb8d1bc8ad071f9c709c24d0d`. The actual comparison base is `5187f1b9bc0832cb28c439f5b8e0996b63b1b072` (PR260). The scientific runtime remains `b31688ce97454456d2afe2300774840340983a6f`; this external helper is not inserted into its168-file execution inventory.

| Check | Measured result |
|---|---|
| Final code/test complete suite | 2,520 passed in475.48s; exit0, empty stderr |
| Coordinator focused suite | 138 passed in38.78s |
| Independent focused suite | 138 passed in41.65s |
| Tool-size pre-fix controls | Two failures, one rejection control passed,135 deselected in1.88s |
| Pre-fix behavioral controls | 14 failures, four positive controls passed,117 deselected in13.21s |
| Corrected growth assertion against old source | One fourth-read failure,134 deselected in1.24s |
| Required lint | Passed for native source, tests and ad hoc scripts |
| Offline wheel/source build | Passed from the617-file code/test snapshot |
| Contract/canonical preservation | Retained16-contract and seven-pair checks; fresh independent match of all14 actual-base canonical files |
| Independent source/privacy repair review | PASS for exact helper/test bytes; no new blocking finding |

The first implementation exposed cancellation and process-group observation failures. Their unknown exits/cleanup states remain unchanged. The reviewed helper now refuses setup success when a group cannot be observed or cleanup is unconfirmed; parent exit0 does not establish descendant termination. All emitted raw streams stay private.

Independent review then identified ignored extensionless/unrecognized-suffix executables missing from the source guard. Both expected and observed membership now follow the maintained suffix-OR-executable-mode rule. Eight controls cover refusal before reservation and after checkout; four tracked-executable controls remain valid.

A separate filed readback concern was confirmed by bounded negative controls and independent review. Hashing now reads only the initial stream extent, with a128MiB bound and30-second loop/readback deadline. A changing, oversized or unverified stream retains an explicit failure observation rather than a fabricated full hash. The receipt preserves the actual parent exit and prior timeout/cancellation reason. Raw bytes are not truncated or replaced. These controls do not guarantee that an individual operating-system read returns or establish a hard overall wall-clock deadline.

All14 behavioral failures were measured in a fresh pytest process against retained helper `ae564945`; no collection/import error explains them. An intermediate134-pass/one-failure result is also retained: its error-text expectation omitted the earlier maintained census identity-change refusal. The corrected assertion still rejects the old helper on its fourth read and retains the one-read/exact-byte requirements. The predecessor's2,499-test pass and all original receipts/snapshots remain historical evidence for their exact bytes.

An actual read-only tool observation then identified a native executable larger than the128MiB tool cap. Filed findingCOORD-PROVISION-TOOL-SIZE-004 was reproduced against the unchanged helper. The successor raises only the executable cap to512MiB; source-tree and stream limits stay128MiB. Sparse272MiB fixtures verify valid-hash acceptance and wrong-hash refusal, while512MiB+1 is rejected before content reads. Hashing remains in1MiB chunks with exact identity checks. No fixture executable runs. The earlier2,517-pass/source/publication review remains historical evidence for its own bytes.

Final full-suite receipt:`e1373e9c5b3092074e54cf77b2a619245e24cf45f754c4b880ee8791d9f5ea9d`. Independent source review:`c3041545727a5c10d64a0040af23a54e207dabf8698b5e92edd769ab61230c63`. The adjacent provenance JSON maps source, test, failure, build and review hashes. The two broader lint observations in unchanged `scripts/validate_id_label_correspondence.py` remain preserved; that file is outside the maintained lint scope and was not modified.

No actual reviewer clone, dependency installation or evidence intake ran for this validation. Public output contains parameterized source, synthetic tests and digest/result summaries; private bodies, operational identities, paths and receipts stay private. This final narrative/provenance delta is reviewed separately from the already tested code.

Exact real request/tool/runtime/caller review, required supplemental checker closure, actual setup/readback and scientific readiness remain separate requirements. Boundary4's distribution method and the historical completed-verifier-return disposition are resolved in their stated scopes. Original outerFAILED1/childUNKNOWN, current baseline/immutability unestablished, all694 candidates, A/B/cutoff limits and scientific gates remain. Production coverage stays0; no SAVE, scoring, merge or release is authorized by this source validation.
