# Frozen science-clone provisioning controls

Date: 2026-11-29 UTC. Issues #220, #228 and #206.
Status: source implemented, independently reviewed and validated offline. No actual
reviewer clone, dependency installation, runtime qualification or scientific
operation has run under this plan. Exact invocation review remains separate.

The existing provisioner can describe six setup commands, but its execution path
does not bind durable cache/temp locations, expected tool bytes, short metadata
leases or complete per-step evidence. Independent finding
TASK45-PROVISION-EXECUTION-CONTROLS-001 was filed before this source work.
The exact-intake implementation is a separate reviewed unit in draft PR260.

## Source and frozen runtime boundaries

Develop a separate parameterized helper in
`scripts/adhoc/provision_science_clone_runtime_20261129.py`, with offline tests in
`tests/test_provision_science_clone_runtime_20261129.py`. The source branch starts
at `5187f1b9bc0832cb28c439f5b8e0996b63b1b072` (PR260); its actual comparison
base contains seven canonical pairs/fourteen files, all preserved byte-for-byte.
The original provisioner/test bytes stay unchanged.

The scientific checkout/package remains at
`b31688ce97454456d2afe2300774840340983a6f`, with its existing 168 execution
inventory and eighteen package outputs. The new external provisioning helper is
not inserted into that inventory. Clone setup does not regenerate inputs, refresh
runtime pins, stage a review, import private evidence, launch a reviewer or grant
scientific readiness. The reviewed exact intake remains a later distinct step.

## Required execution design

1. Require explicit owned source root and expected owner HEAD, exact clone
   revision/tree/origin, absent destination and absent attempt, configured CLAW
   root, absolute Git/uv/base-Python bindings and expected hashes. Bind the Codex
   binary by path/hash for later runtime comparison without invoking it. Verify helper,
   source, canonical and hidden-index state before any child mutation. A plan
   may perform bounded read-only identity checks, but creates no state and starts
   none of the provisioning commands.
   Executables are streamed under a512MiB bound, including native tools larger
   than128MiB. Exact hashes remain mandatory; source-tree/stream limits remain
   separately128MiB. No tool is invoked merely to establish its content pin.
2. Reserve the absent destination and private attempt exclusively under a short
   context-managed metadata lease. Repeat ownership/identity/absence checks
   inside the lease. Use a single-writer attempt guard. Release the metadata lease
   before network transfer, dependency resolution/building, interpreter probes,
   tests or worker execution. Any later local checkout metadata section receives
   its own short lease and repeats its relevant guards.
3. Bind durable TMPDIR and cache roots below the explicit owned attempt. Pass the
   exact paths to every relevant child, including uv's actual cache argument or
   environment. Reject symlink/nonregular/traversal or overlapping output paths.
   Do not rely on the old environment filter propagating UV_CACHE_DIR.
4. Execute only the reviewed explicit argv sequence against the pinned origin and
   revision. Check expected tool bytes again before use. Bind time limits and a
   cancellation policy before execution. Persist each step's full stdout/stderr,
   actual argv/cwd, start/end times, exit or timeout/cancellation state and stream
   hashes, including successful stderr. Preserve partial clone/install bytes and
   every failed attempt. An occupied attempt/destination is never an implicit
   retry, cleanup target or overwrite request.
5. Verify checkout origin/HEAD/tree, tracked bytes, hidden flags and actual-base
   canonical membership before installation and again afterward. Keep dependency
   installation and probes outside metadata leases. Use the clone's own
   interpreter for the retained environment/contract probe; enforce expected base
   Python, isolated prefix/import origin, locked distribution versions and exact
   CLAW contract pin. Preserve its complete result privately.
6. Bind setup output to the existing fourteen-key scientific runtime contract,
   distinguishing unchanged source/contract identities from newly measured
   clone/interpreter identities. Setup success is not a native science readiness
   receipt. Emit an explicit measured/incomplete classification for any required
   runtime binding not yet established; do not manufacture readiness lineage.
7. Publish completion exclusively with fsynced pending bytes, exact hash/readback
   and directory durability. A post-link failure may retain a complete marker;
   inspect it and never repeat or replace it. Keep private operational paths and
   host/native identities out of public provenance.

## Offline acceptance matrix

- Planning creates no destination, receipt, cache or provisioning child.
- Exact tool/owner/HEAD/tree/origin/hidden-index/canonical mismatches refuse before
  the affected unsafe step.
- Durable TMPDIR/cache values reach each relevant synthetic child. Unapproved
  inherited redirects, credentials and arbitrary environment variables are not
  serialized into public output.
- Lease refusal and owner change prevent reservation/checkout mutation; exception
  paths release the context. Synthetic install/probe steps assert no metadata
  lease is held.
- Successful stderr, failed stdout/stderr, nonzero exit, timeout and cancellation
  remain in complete private step evidence. A partial failure cannot be retried
  at the same occupied attempt.
- Symlink/FIFO/nonregular roots, receipts and output components fail promptly;
  outside sentinel bytes remain unchanged.
- Synthetic own-clone probe distinguishes wrong interpreter/import/contract pins.
- Completion publication failure tests cover before/after link durability and
  inspection without overwrite. Concurrent same-attempt invocations permit only
  one writer.

Use focused offline tests while implementing, then the complete suite on the
frozen final candidate with test state outside all protected runtime trees.
Obtain independent source/test/privacy review, meaningful pre-fix negatives for
repaired findings, normal reviewed publication and exact remote-head/CI readback.
A later actual provisioning invocation requires its own exact reviewed binding;
this source plan is not that invocation.

## Scientific and historical limits

Production coverage remains zero; all 694 candidates and the unfrozen A/B/cutoff
remain. The one first32 excluded partial canonical save is preserved; current
Fresh36/32/47 drafts remain unsaved. Original twenty initial pairs, ten separate
drafts, thresholds and source-fidelity uncertainty remain.

Boundary4's separate source/provenance method is resolved. The historical complete
verifier-return artifact is accepted in its stated scope; original outer FAILED1
and child UNKNOWN remain. Current exhaustive baseline, source immutability and
scientific readiness are not established by either disposition. There is no
additional live SAVE, scoring, provider call, merge or release in this plan.
