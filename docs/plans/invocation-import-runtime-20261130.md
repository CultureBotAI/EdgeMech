# Proposed bounded handling of invocation import-path multiplicity

Date2026-11-30. Issues #220/#228. This plan follows a measured refusal, not a
generic readiness hold. It authorizes no live execution by itself.

Original-A invocation preparation exited1 before creating either output or
reserving a reviewer. The retained failure63dba95c reports
`Canary runtime changed: distributions_sha256`. Both original canaries remain
valid evidence of their measured operational executions; neither is repeated.

The separately staged read-only diagnostic
`inspect_invocation_import_runtime_20261130.py` (05fea07d) was source-preserved
before use. Actual diagnostic receipt936e4f36/stdout38081c25 shows all14 original
receipt fields match before import,171 distribution entries and one src path.
Importing the unchanged invocation imports the unchanged calibration helper,
which unconditionally prepends src. The result is172 entries and two identical
src paths. Only the distributions hash differs. In that diagnostic process only,
keeping the first src occurrence and dropping the later one restores171 entries
and all14 original fields. It does not restore path order: before=[H,S,*T],
after=[S,H,S,*T], counterfactual=[S,H,*T]. Independent finding
TASK89-DIAGNOSTIC-PATH-ORDER-001 corrects the earlier interpretation that this
removed the introduced entry. Original source/results and the earlier plan
beforeimage are preserved. No installed package/source/receipt was edited.
Distribution equality alone does not establish unchanged import precedence.
This counterfactual is not an execution qualification.

## Prospective smallest adapter to examine independently

A separate parameterized source helper could preload the exact pinned original
invocation modules before calling either original preparation or reviewer
entrypoint. It must require an entirely fresh interpreter, exact clone/cwd/HEAD,
same interpreter and all14 receipt bindings before import. After import it must
accept only `after_sys_path == [exact_clone_src] + before_sys_path`, with that src
already present exactly once. It may then remove only that single introduced
entry and require the full original path sequence, every14 binding and every
source/receipt hash to match again. Any other import effect or mismatch refuses.
No runtime function, metadata serializer, package version, receipt field,
scientific comparator, threshold or original source is monkeypatched or changed.

The possible adapter's actual source/request/plan/run must be hash-bound in a
separate durable caller receipt. It may call only the original prepare-invocation
or reviewer-plan/run entrypoint, with exact original package/session arguments
and no model/add-dir/auth/policy options. It must preserve exclusive output,
fresh-session, original same-clone receipt, package/proof and ending-runtime
checks. A plan is read-only; actual execution requires independently reviewed
source/tests/exact plan. All partial outcomes stay immutable, never retried.

Independent source-based review conditionally accepts this as a separate
coordinator caller outside the frozen clones, whose original execution inventory
does not attest external callers. Its full source/request/command/result lineage
must stay separate, and it must never be presented as an original pinned child
helper or added to reviewer navigation. Implementation/tests/publication and exact
caller-command review remain required; matching14 fields alone is insufficient.
If an implementation changes original inputs and requires a new package/runtime
binding, do not hide the addition or claim original qualification: implement a
separate reviewed prospective source/package transition while preserving all
original IDs, evidence, thresholds,20 initial pairs,10 final drafts and histories.
No changed core source is installed into the frozen clones under this plan.

Required regressions before any adapter use: original import-induced mismatch
in a fresh process; exact single-prepend acceptance; unexpected path changes,
changed distribution metadata, wrong original source/hash/head/interpreter,
occupied output and preloaded-module refusal. Original callbacks must still
reject invalid receipts/packages and prevent launch/save at their boundaries.
A normalized execution must not be inferred from diagnostic-only results.

Review the finite source/result/contract question first. Do not rerun source
restoration, setup/intake, completed A/B canaries, Task85 saves, membership,
provider calls or synthetic census timing diagnostics. Production/calibration0,
all694 and declared-only historical timestamp qualification remain unchanged.
