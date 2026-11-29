# Existing-worker readiness under issue220

This source branch addresses READINESS-PATH-67-001, filed before implementation:
the maintained v3 launcher creates a child session, while current preparation is
restricted to the existing native worker. A direct occurrence SAVE produces no
complete readiness lineage. The independent source/design review recommends a
versioned producer and corresponding current/retained-original consumers.
Historical v3 semantics and shared CLAW RecordReview remain unchanged.

READINESS-PATH-67-002 also qualifies the earlier private decision: v3's producer
observes the child exit; its verifier checks recorded metadata consistency. The
verifier does not independently recover that canary's actual model/session.
Native actor and task evidence must be measured, not copied from a success claim.
The private independent report is pinned by
7e4bb3f6a7b71ce869603991cee7545190fb4acf82a5dd452db544b2079c0115;
its findings are pinned by
ffd792e084d19dc10a4cc323c80ce69afeec6867fd6eb514b17307e8bd287adb.

The actual comparison base is b31688ce97454456d2afe2300774840340983a6f.
All fourteen canonical files at that base are preserved. This is a separate source
distribution; original evidence branches, private bodies/operational identities,
frozen science package and completed canaries are not amended or replayed.

The first implementation unit is strict, offline binding of an existing native
task in identify_m5_worker_20261116.py. It requires privately expected session,
turn, model, effort and session working directory, original session metadata,
a complete start/context/terminal sequence and exact retained prefix bytes.
A completed task is never represented as termination of the still-running native
process. It grants no readiness scope, credential claim or live command authority.

Subsequent integration must be reviewed as one coherent candidate before use:

- An explicit edgemech-existing-worker-readiness/v1 contract in the maintained
  producer, retaining all fourteen runtime keys and exact package/input/execution
  pins. Actual SAVE and CHECK use the maintained production path once, with
  exclusive attempts, durable command evidence and preserved partial failures.
- An operation-result stage followed by read-only terminal-evidence finalization
  if native task completion is only observable afterward. Finalization cannot
  repeat SAVE or CHECK. Missing actor/terminal/command evidence cannot pass.
- Strict schema dispatch in current receipt and scientific invocation consumers;
  a versioned invocation envelope declares the readiness contract. Unknown or
  malformed schemas fail rather than fall back to v3.
- Complete retained-original #209 replay of the new private task/command lineage,
  with native identities, chronology, exact source/runtime and canonical parity.
  No execution of historical commands. All fifteen phase roles, twenty initial
  pairs and ten separate final drafts remain required.
- Fresh-process synthetic positive and adversarial tests, complete suite,
  contracts/lint/build, independent source/privacy/append-only review and exact
  published-head readback before a separately reviewed runtime/package transition.

No passing receipt, new live SAVE/CHECK, provider access, scientific launch,
calibration score, production credit or merge is authorized by this branch.
An existing exposed worker remains exposed even in a directory called reviewer-a.
The two actual original scientific sessions and their independent identities
remain required. No reuse of old receipts as current authority, no new environment
or package placement until a precise changed acceptance fact is identified.

Provenance: UTC2026-11-29, issues220/228. The selected separate-distribution method
and acceptance of the historical complete verifier return resolve their generic
bookkeeping questions only. Original census outerFAILED1/childUNKNOWN, all694
candidates, A/B/cutoff and scientific gates remain unchanged.
