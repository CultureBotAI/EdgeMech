# Provisioning control finding and triage

## COORD-PROVISION-PLAN-ORDER-005 — filed before repair

The first real setup failed at its final probe after five exit0 setup steps.
The parent built PATH in tool insertion order, while the persisted plan sorted
those keys. The probe reconstructed a different environment digest.
Private pre-fix triagec2af4f7e and unchanged failed attempt are retained.
Two fresh-process offline failures reproduce the serialization distinction;
the changed-PATH rejection control passes. See the
[repair and exact failure scope](science-clone-provisioning-plan-order-20261129.md).
The earlier findings and no-execution statements below retain their historical
source-review scope; they do not erase the subsequent failed attempt.

## COORD-PROVISION-TOOL-SIZE-004 — filed before repair

A read-only tool observation found an intended executable of284118160bytes,
larger than the helper's128MiB executable limit. Receipt
b9c0efdb15f226a6b8e1d6d56c7c010aba60f6c921a85bed589daea7a0f94426
retains exit1 from a separate guessed Git-path stat failure; neither that exit
nor the tool-size observation is an execution success or a content hash.
The exact Task52 candidate/source8d0256bc and prior validation remain retained.
Before repair, add synthetic sparse272MiB acceptance/hash-rejection controls
and a512MiB+1 pre-read refusal. Raise only the executable bound to512MiB;
tree/stream limits and exact identity/hash guards stay unchanged. No actual
clone, install, intake, agent or scientific operation is authorized by this fix.

The unchanged helper8d0256bc failed both272MiB controls in a fresh pytest
process (2failed/1passed/135deselected,1.88s), receipt
27959af4b43c6571cbf654ee674d677fdd7f7545cdee73114f104dc5ce71f1ec.
The valid tool was refused by size and the wrong-hash control could not reach
hash comparison. The oversize pre-read refusal passed. Snapshot
0010c1623b2965ec1f9d4f9e92ea89b8a5ce5cecb8b406a5c04a2be996b349ec
preserves the exact old helper and new tests. The successor changes only the
executable limit to512MiB; final validation and independent delta review follow.

The exact successor3608e1f1/testb00493dc passed138 focused tests in38.78s;
independent Task53 passed138 in41.65s and accepted this repair with no new
blocking finding (reportc3041545727a5c10d64a0040af23a54e207dabf8698b5e92edd769ab61230c63).
Final complete suite passed2520 in475.48s, exit0, receipt
e1373e9c5b3092074e54cf77b2a619245e24cf45f754c4b880ee8791d9f5ea9d.
Required lint and offline build passed. Actual setup and final publication
acceptance are distinct boundaries; the predecessor's2517-pass and Task52
publication review stay unchanged and are not attributed to this successor.

Date: 2026-11-29 UTC. Issues #220, #228 and #206.
Finding: TASK45-PROVISION-EXECUTION-CONTROLS-001.
Severity: high for the future real execution boundary.
Status: filed before implementation; final source repairs independently accepted.
No actual provisioning, installation or intake has run.

The independent retained six-command plan was accepted as a plan. Source review
of `provision_reviewer_clone_20261117.py` at
`5ef3117ec912885a7ed8ee8f903198b0e0a4e5783d30bedf4f046f255c0d6292`
identified four concrete execution gaps: no scoped metadata lease/caller guard,
UV_CACHE_DIR filtered from the child environment, discarded successful streams
and truncated failed stderr, and recorded rather than enforced tool identities.
Its tests remain at
`47ac3ac9290f183cac2d4a68f01884a5ae630a23e79ee7d13fdb6980d96c199a`.

The implemented repair is a separate external helper and offline tests.
[The implementation plan](../plans/science-clone-provisioning-20261129.md) defines
the acceptance matrix and separates setup evidence from scientific readiness.
The historical provisioner, failed attempts, scientific runtime and canonical
pairs are preserved. Existing plan evidence is not rewritten as execution.

TASK45-EXACT-SCIENCE-INTAKE-002 has a separately reviewed source implementation in
PR260; actual intake has not run. TASK45-RETAINED-PREFLIGHT-CLOSURE-003 remains a
precise later checker/readiness-evidence boundary, not a reason to repeat census
or provider work or change the frozen package.

## COORD-PROVISION-CANCELLATION-001 — filed before repair

The first successor boundary suite had114 passes and one meaningful failure in
32.99s (receipt7877e54414dfd152285c05e2c5a41483c909123d0a8e76b88e8de15a2fbf37ba).
A repeated cancellation can interrupt subprocess.wait during child cleanup and
leave the recorded exit unknown. The original null exit and failed assertion stay
unchanged; no success is inferred. Exact executed source4ab632f6/test0a1d9fc4 are
preserved in private snapshot51dc0731bf6639ad159b29c325a9cfe89c48ec163837101b2edb1d3db07ad4eb.
The repair must tolerate repeated interruption during bounded reaping and record
any unconfirmed cleanup separately. This finding precedes that source change.

## COORD-PROVISION-PROCESS-GROUP-002 — diagnostic triage

The next run had115 passes and one failure in34.08s, with the cancellation test
passing. Receipt3548f512193af6369f25344f7be509580d47da501da0face2cd9cc104e2526ed
retains a PermissionError while signaling an orphaned synthetic descendant on
macOS. The parent step was not promoted to success. Preserve that result and
diagnose the single unchanged regression under the permitted process-control
context before changing source or expectations. No real clone/install or worker
process is involved; no permission/model/policy setting is changed by this triage.

The unchanged single regression then passed (1passed/115deselected,1.41s) under
the scoped authorized process-control test command, receipt
c77df0d2a34ba2dd63e20ea61f5022d1f47b7455e44a1880c00709959391a79a.
No source or assertion was weakened. The earlier receipt retains parent exit0,
execution_error/PermissionError and cleanup_confirmedfalse; that is a failed step,
not a successful descendant-termination claim. Complete validation will use the
same own-child signaling context while keeping all fixtures in the durable test
namespace. Actual provisioning remains separately held.

Full rerun03 was114passed/2failed in32.70s (receipt
6edbc6597f434ec1a0d8a5fde845e0d3bfcdcd935da5c8bcbd241f6a4b994cfe).
That contradicts treating the single-case pass as resolution of process-group
visibility. PermissionError can arise during post-exit group inspection/signaling,
including an output-limit case. Before further source change, the disposition is
to distinguish measured parent exit from unknown group state, retain the original
termination reason, avoid repeated cleanup after a failed attempt, and refuse
step success whenever group visibility or cleanup is unconfirmed. The same
failures and the earlier single pass remain immutable evidence.

## TASK50-EXECUTABLE-SOURCE-MEMBERSHIP-001 — independent finding before repair

Task50 independently passed all117 focused tests but held source acceptance:
ignored extensionless or unrecognized-suffix executable files under scripts/src
escape the suffix-only membership sets. Both observed disk and expected tracked
membership must use the maintained suffix-OR-executable-mode rule. The finding
is retained as53b13fbc0fce16b446315e43d8d4545d9f2aba0f702ecdd9842d73813bea7caf;
reportb38b064ec6aaf1e5a5c409b435e8d25f2464e4065f774430b01eb055b57b3fbd.
This is a source finding, not an additional reviewer-executed reproduction.

The same candidate ae564945/46e00645 passed2499 full tests in474.94s, exit0,
receipt3c9c0aeea8b7345438702040b303f966a2ce658311ffca30232e5dd2657db9ff.
That result, its snapshot8436e52b and earlier failures remain unchanged; the pass
does not cover the newly identified distinction. Add before-reservation and
post-checkout negative controls plus tracked-executable positive controls before
repairing the source.

## COORD-PROVISION-READBACK-BOUND-003 — filed before repair

The coordinator separately filed source-level concern9a0f036902a65a909759738010807373e45cfde52aaa1f720e2c29e2d660f74a.
stream_pin reads to EOF while the imported deadline defaults to no active bound
outside a lease. An unconfirmed writer that keeps appending can extend readback
indefinitely; a later size/mtime check runs only after EOF. Readback failure can
also escape finalization before the step receipt is published, obscuring the
original measured exit/termination in the structured receipt while raw bytes
remain.

Triage: preserve raw bytes and the initial candidate; add bounded growing-stream,
elapsed-deadline, oversized-stream and receipt-failure regressions, then bound
each stream observation and retain explicit unverified status on failure. Do not
invent a full-stream hash or promote an unknown group to success. This concern
was not delivered by the refused active-screen steering attempt, so Task50's
report is not claimed to independently validate it. The successor needs separate
independent review. No live clone/install/intake or scientific action follows.

The18 new controls ran unchanged against ae564945 before source repair:
14failed/4passed/117deselected in13.21s, receipt
717c24ee7c24c72ae99f0380b012024c6986dbfce8c1b458c42e1a7b48c1f094;
snapshot2c1d71813a7b9e421fcace9a517c6f4e49f9626014476357cfb202af87c3c439.
Eight executable-membership cases failed to refuse; the bounded growing-stream
guard observed a fourth read, deadline/size controls failed to refuse, and three
readback failures escaped before a retained step receipt. Four tracked executable
positive controls passed. No import/collection failure accounts for these results.

The successor aligns both membership sets, limits each stream observation to its
initial extent,128MiB and30s of loop/readback time, and preserves an explicit
unverified stream observation in the failed step receipt. Local regular-file
reads still depend on the operating system returning from an individual read;
this is not a hostile filesystem or kernel-hang guarantee. Raw streams are never
truncated or replaced. Required successor validation and independent review are
recorded below; earlier2499/117 passes apply only to the preserved pre-fix candidate.

Focused05 retained134passes/1failure in38.96s, receipt
8b85ae890466cfcc206446a8f975b2ca8fdca474f7cab626cee6ba1af552ac22.
The growing-stream observation now stops after the initial extent, but the test
expected only the local Stream-changed message. The maintained census handle
correctly raises its earlier Census-input-changed ValueError on context exit.
Triage before test correction: accept that exact maintained identity-change
message while retaining the one-read and exact-retained-bytes assertions, then
recheck this corrected regression against hash-bound original ae564945 in a
fresh process. Source8d0256bc remains unchanged; no guard is weakened.

## Final exact-source disposition

Independent review1052250b8ddd13352536243b102f4826abad0ef747d86bd530b83b69b446b522
accepted both final repairs on helper8d0256bc/test23095328, with135 independent
tests passing in39.96s and no new blocking finding. The corrected growth test
still fails against exact old ae564945 on its fourth read, receipt
c9eaa70a200bc6fd9823450fef3fe9f642d81017cf4d386edaab77c9d5768a00.
Final complete suite2517passed/481.92s, exit0, receipt
a85e88642963cc5f444f225d729d4d85c43f2faf02eb1fde2d45378c013d3d87.
The original holds, failed receipts and source/test snapshots remain unchanged.
This closes the reviewed source findings, not the separate exact invocation,
actual runtime/intake, scientific readiness or publication/merge boundaries.
