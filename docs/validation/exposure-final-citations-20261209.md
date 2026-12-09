# Exposure final citation consumer — source qualification draft

Date: 2026-12-09 UTC. Issues #220, #228 and #267.

The new `scripts/adhoc/replay_exposure_final_citations_20261209.py` consumes an
explicitly registered exposure/nonpaper final seal through the unchanged
qualified stage and parent interfaces. It does not reinterpret the legacy
profile or claim membership in an older authorship freeze.

## Interface and preserved behavior

The library entry is `replay_exposure_final_citations(phase, graph,
parent_adapter=..., parent_kwargs=..., registration_pin=...)`. It has no
operational CLI, loader, writer, dispatcher of workers, SAVE or score function.
The Root-owned host must first qualify the real graph and independently bind
the new source and complete external registration. The old host does not
automatically dispatch this new entry.

External registration schema:
`edgemech-exposure-final-citation-registration/v1-candidate`.
It binds the exact new implementation, unchanged phase/stage/parent source pins,
the genuine issued phase request, exact external config, canary or batch
selection, explicit citation-only counts, independent source acceptance and
complete independent registration-projection acceptance. Absolute external pins
carry path, SHA256 and byte count; native relative pins retain their original
two-field shape. Regular-file reads reject symlinks, identity changes, wrong
hashes/sizes, duplicate JSON keys and nonfinite numbers.

Config schema:
`edgemech-exposure-final-citation-config/v1-candidate`.
Its seven fields are schema, review_profile, manifest, selector, stage_context,
final_seal and audit. The fixed profile is the existing nonpaper applicability
profile, with the existing exposure seal schema/scope and genuine parent
context. The registration is separately introduced after original authorship.

The consumer preserves the source-qualified ModuleType/function/StageGraph
checks, unused graph condition, exact stage request and active graph boundary.
It opens the original parent context once and performs actual parent rechecks
before and in finally after the stage action. The old StageSession's copied
OriginalProjection checks alone are not described as original-source replay.
Every attempted dispatch is spent; failure poisons the graph. Stage restoration
and all external/caller source rechecks remain on exception paths.

One top-level `check_final_v4` intrinsically performs the complete ten-case,
sixty-axis final replay. No separate validate_final, seal or canonical action is
added. Whole sealed input unions, original input unions, runtime, identities,
exposure, audit, aliases and native literal/authority qualifications remain
governed by those unchanged native checks.

The typed projection derives from the retained legacy citation code, with
explicit duplicate/omission guards for all case/source/axis and evidence
partitions. Inspection contexts receive no proof, quote or capability credit.
Paper direction requires the exact claim-and-literature binding. Structured
refutation cells require native eligible coverage for exact field, dimension,
scope and polarity. The separate original twenty-pair and finalizer obligations
are not replaced by this receipt.

A batch requires a separately pinned canary with the exact stable projection,
configuration, sources, runtime, parent correspondence and identity. The original
clock remains unchanged. Boolean/integer distinctions are preserved. The
result keeps false admission/approval and zero calibration/production credit.

## Source lineage

The typed projection derives from legacy citation source SHA256
`35f45e2142e540784fa83eb3e96b9239dfe71916c8ca31695bfd7dd3c75a169c`.
The finite source-axis denominator derives from its maintained legacy
correspondence helper. The original consumer remains unchanged.

The statically reviewed external native contracts are:
- phase: `fd245bcffb78d7e792d00a45ba5dc43725c9f4e3b8987986e805bca134ec19e9`;
- stage: `86fabe2023ba1bb87e0b5863e6bbb57f1dd0ef3800d4ef51838d9354e5843eda`;
- parent adapter: `59c199780d2c8618e14ab2db1f30c9a8dc98b68d39691464be7b9e9cb1a895b2`.

These are external registered dependencies, not newly copied into the old
runtime or silently imported by this consumer.

## Focused validation and limits

The source and tests were Git-tracked before execution. The retained initial
component runs passed 61 and 64 synthetic tests. Independent static review then
found two real-interface contract gaps before any live use: the graph audit ran
before stage activation, and prior canary registration checks omitted the full
issuance/independent-review contract. Those candidates and results are preserved.

The successor moves the same audit inside activation before StageSession
construction, retaining the native path/registry checks. Current and retained
canary registrations now use the same static verifier for schema, issuance,
issuer/time, exact grants, source review and the complete configuration-review
projection. The historical native request is checked without substituting the
current request or restamping its issuance.

The final focused successor run passed 75 tests. The fixture now enforces actual
sys.path transitions and a distinct synthetic live registry, with restoration
on success and failure. A fresh-process ordering mutant reproduces the original
inactive-audit refusal and retains a positive file-hash control. Three additional
fresh-process guard-removal contrasts each produced one expected DID-NOT-RAISE
failure and two positive passes. The additional removed guard is retained-canary
registration validation. The earlier two altered fixtures
produced one expected DID-NOT-RAISE failure and two positive passes. The removed
guards concern actual parent-context correspondence and inspection proof
exclusion. A predecessor contrast executes only the unchanged legacy entry
function in isolated synthetic globals to demonstrate its fixed-profile refusal;
it does not import or replay the old native runtime.

Final source SHA256:
`e824e5b2d6d197d3dcc610b17f0ae3d4ac60dca389d8e7a094b02799db152c30`.
Focused test SHA256:
`ed6bda48bf7497438e223d86518acbbb842281ba921132a4a678de9b4e6b2190`.
Final focused stdout SHA256:
`0247621cf7ea41bec5854e7dac77f6cfb137ab5c30f5955864406700c962a38e`.

The lifecycle modules in these tests are explicitly synthetic. They exercise
the new boundary logic, cleanup and complete typed fixture shape; they do not
establish a genuinely qualified native StageGraph, private-data integration,
literal scientific evidence validity or a real canary. Real native-interface
qualification and the independently registered canary remain unmeasured.
Root will choose their exact separately reviewed scope.

An earlier optional local lint attempt could not run because that interpreter
lacked the ruff module; that refusal remains preserved. The later required
lint run passed. The contract check verified all 16 files, and the isolated
offline build completed successfully with its build streams retained.
The first full-suite collection failed with an incompatible shared import
binding. Its output remains separate from the corrected complete-suite run
using the explicitly pinned installed shared bytes. That run returned exit zero:
**4146 passed, 1 skipped and 52 subtests passed in 5312.68 seconds**, with empty
stderr. Post-run checks verified all 345 installed-file hashes and exact equality
of source and tests to the build snapshot. The separately recorded terminal
observation preserves the original invocation and does not invent an exact
process finish timestamp. Source and tests are unchanged from the build snapshot;
this later validation narrative is a documentation delta.
Final independent publication review and exact public-head readback remain pending.
No actual private input replay, native import/call, canonical mutation,
scientific reassessment, acquisition, source quota change or merge occurred.
