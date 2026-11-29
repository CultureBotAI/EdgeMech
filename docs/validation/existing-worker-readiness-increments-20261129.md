# Existing-worker readiness increments, 2026-11-29

These are tested internal source increments, not a complete readiness producer,
runtime deployment or authorization for live SAVE/CHECK. The actual comparison
base is b31688ce97454456d2afe2300774840340983a6f; its14 canonical files are preserved.
No source in the frozen actual science clone or original evidence branch changed.

Independent Task69 review of the preceding identity increment ran89 tests
successfully and filed EXISTING-TASK-TIMESTAMP-69-001 before repair. Out-of-range
offset minutes could normalize through Python's datetime parser. Four fresh-process
negative cases reproduced that defect; four valid-offset controls passed.
The exact prior source and reviewer results remain private and unchanged.
The successor bounds numeric offset hours to00–23 and minutes to00–59. Both signs,
UTC and nonzero valid offsets are exercised. Final identity suites:97 passed1.47s;
receipt ea76ca3ec7af64020e7a346027fc0685d7afcc052a7024060d4cad00b615f58d.
Pre-fix receipt457a141259c652e260744625ad23d7d87fba4cb4b56713956ff6462fdf803812
retains four meaningful DID NOT RAISE failures. Independent successor review is
still required; the old89-test review is not approval of changed bytes.

The maintained worker module now has an optional ExistingProductionCommands
recorder for the unchanged production preparation/save/check sequence. It writes
an exclusive invocation before each command, then fsynced stdout/stderr/result
with actual timestamps, cwd, argv and exit. It refuses reordered/rebound commands,
changed environments/output roots and reused attempts. Any execution, stream or
response-parsing failure prevents advancement. A successful synthetic SAVE followed
by a CHECK or stream failure preserves the canonical pair and incomplete evidence.
No failed attempt is cleaned or retried, and no process exit is invented for
timeouts/start failures. The recorder emits command evidence only: no readiness
receipt, native client, provider call or credential claim.

The default v3 call path retains its validator and semantics. The combined
prospective/historical worker suite passed89 tests in161.49s, exit0:
receipt28657abfbf0bc0b3af018e7f15679bc4ed98cea55c1215f8a9fd2890ee748357.
A RuffI001 fixture-import formatting failure was preserved before its two-line
correction. The resulting25 prospective tests passed15.19s:
receiptab235150ea4c3ffed59ff0218d5f6b05090ecc257f2530efb64b9142929a02b5.
Final unit lint passed:
receipt15833fa77687784625fff031acb8cf59926ea1a5e474937b27ea568070944c7e.
These saves/checks use isolated synthetic fixtures and grant no campaign credit.

Source pins at the command-recorder increment (historical):
- identify_m5_worker_20261116.py:5f013f4bf98f127b3e269644608f1bbd5ffcbf72c1ab0e4b1941f14e24bc36ec
- run_m5_review_worker_20261116.py:ce564cdb8fe907958af6f4c1d66a5bc18fcea01d8dc12d24ec2c191712bfa671
- test_existing_worker_task_identity.py:58dd7de4f02604e0872dc52642a65d965716876b700b0d6674e70f4b3fea6f02
- test_existing_task_offsets.py:cfa3ef5b9d1c52d53ede57945ccd4153d22595085d3b9a4775021b29e0e2f266
- test_existing_production_commands.py:9273cd803a44328d48b6d7d15d6cbce9cb3eb48d93131272333913aebb994e33

At that increment, still required: the owner/short-lease and immutable-operation boundary; active
snapshot and completed-prefix extension; durable no-replace finalization; strict
current consumer/schema and original retained #209 replay; explicit provider/launch
scope refusal; full final suite/contracts/build and independent complete candidate,
actual-base privacy/append-only and exact-public-head review. No passing readiness
interface is claimed from the internal components or their focused tests.

Purpose/inputs/outputs/date are documented in the maintained helpers. Provenance
issues220/228; timestamp preservation finding remains linked to existing issue244.
The resolved separate-distribution and historical complete-verifier dispositions
are retained precisely. They do not change outerFAILED1/childUNKNOWN, current
baseline qualification, all694, A/B/cutoff, scientific coverage0 or merge holds.
