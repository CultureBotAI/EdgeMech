# Task70 repair successor,2026-11-29

Issues220/228. Independent Task70 review retained263passed/1failed and two
meaningful lease-publication refusal failures with two controls. Its report SHA
1c2d1525c725baf2b52f20f139ae80bd303661f191a45a277f67e2b428385145 and findings SHA
61cf4a322c0df45feae3ddb5ec24a4181565ec33224193649c3eb95cd3f4fe41 remain unchanged.

EXISTING-READINESS-LEASE-70-001 was filed and triaged before repair. Both stages
now capture their actual lease token and a monotonic deadline, check again after
heavy replay and before writes, and guard publication after pending bytes are
flushed and before atomic no-replace linking. A final readback checks the lease
again. Partial files and complete post-link markers remain preserved; failure
never authorizes retry or overwriting another attempt or another owner's lease.

EXISTING-READINESS-ASSERTION-70-002 matches the coordinator's independently filed
READINESS-TEST-PROMPT-PATH-70-001. The test now preserves explicit session-root
binding and checks every exact private initial_readiness dependency path. An
injected private receipt path must fail. The generated prompt is unchanged.

The affected29tests passed131.47s, exit0, receipt
540aeb3d7ef7a566009be63194f92b947a5e03f89c0514b6b31a94891ca4f0f1.
This includes12lease/deadline controls and negatives over both operation stages
and replay/pending-fsync boundaries,9operation/finalization tests and8retained
two-original replay tests. All operations are synthetic fixtures. The old failed
runs and tested source copies remain private and unchanged.

Successor pins:
- existing_worker_readiness_20261129.py:
  1f40c7e2ade64367d0d160ac9adc3a9aab88e0ead9bfdfd95317ff76700ce37e
- test_existing_readiness_originals.py:
  a003c68f55118afaf3a70c6ffce985b2de1c582d59648930682cd405a53bc3bf
- test_existing_readiness_lease.py:
  4999f288ced3aca3b5e812a29684ed170010b0838835704fdea233f61dfff09d

These pins describe the preserved Task71 review input. That review completed:
33 focused and9late-publication tests passed. A distinct final return-pin gap
produced two meaningful refusal-test failures and one passing control. Its
EXISTING-READINESS-RETURN-PIN-71-001 finding was filed before the next repair.
The superseded complete-suite run was deliberately terminated, child exit-15;
it has no passing terminal verdict. The next successor is documented in
existing-worker-readiness-return-pin-20261129.md. Final build, exact public-tree
validation, source/privacy/append-only review and remote-head readback remain separate.
Actual configured-owner and native runtime use are not established by mocked
fixture integrations. No live readiness receipt or additional SAVE/CHECK exists.

The source work is independent of unresolved global A/B accounting. Both scoped
parent dispositions remain consumed; scientific production0, all694, original
outerFAILED1/childUNKNOWN and original evidence are preserved. No merge/release,
new native worker/client, model/settings/auth/policy change, provider call or
historical canary replay occurs in this successor.
