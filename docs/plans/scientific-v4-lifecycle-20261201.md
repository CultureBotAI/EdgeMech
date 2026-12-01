# Scientific v4 lifecycle integration

Purpose: issues [220](https://github.com/CultureBotAI/EdgeMech/issues/220) and
[228](https://github.com/CultureBotAI/EdgeMech/issues/228). Date: 2026-12-01.
Source base: `8503d78678bb5186516c164cb6d812988c400fc8`.

The current scientific lifecycle selects the legacy occurrence validator.
Adding v4 modules to a package inventory does not change that selection.
The first implementation slice is a fixed-profile execution/case-binding reader
and validation helper under `scripts/adhoc/`. It reuses the published v4
validator and local-action implementation. It is not a usable reviewer launcher,
a package freeze, profile admission, or permission to SAVE.

## Observed integration gap

The existing author imports v1 and constructs four literal proof kinds
(`author_m5_review_data_20261116.py`). The initial seal validates those kinds
and calls v1 (`seal_m5_round03_initial_20261116.py`). Invocation prompts,
same-clone readiness, pair replay and finalization also select legacy commands
or results. These consumers remain unchanged in the first slice.

The pair mapper currently resolves every linked evidence ID through
`sidecar.proofs`. V4 additionally retains inspection context in a separately
anchored catalog. Later coherent integration must preserve the whole review,
all assessment/dimension/finding links and original source identities across
both disjoint sets. Context contributes **zero proof, quote or capability
credit**. It cannot replace a literal paper or qualified exact witness.
Existing paper identity, literal spans, dual-axis links and source-wide quotation
limits remain unchanged.

## Two times of trusted binding

Before authorship, independently reviewed package inputs select the fixed v4
profile, exact implementation/runtime and validation protocol, original cohort,
and justified policy/context-classification inputs. A submitted callable name,
self-selected policy or recognition boolean cannot confer trust.

After a case is authored, a separate trusted caller binds its complete review,
packet, sidecar, source closure, anchors and permitted local action. Expected
registration, anchor and runtime digests come from that independently bound
caller. Recomputing hashes from submitted files is an integrity calculation,
not authorization. Canonical JSON object digests and raw file hashes remain
distinct.

The reader must preserve exact root and source/runtime identities and reject
changed, missing or extra binding fields. Validation must use the fixed existing
v4 path and retain its complete result and actual failure evidence. It must not
manufacture future reviewer identity, review hashes or timestamps. The old
validation protocol's `save:false` remains unchanged; any later storage action
requires its own explicit outer binding. No production registration is shipped
by this slice.

The pure entrypoint is `scientific_review_binding_20261201.validate(root,
selector_pin=..., manifest_pin=..., case_binding_pin=...)`. Each argument pin
contains a repository-relative path and an externally expected raw SHA256.
It writes no result files; the caller retains actual invocation evidence.

The selector uses `edgemech-scientific-review-execution/v1`, exactly ten
original case entries, and distinct reviewer-a/reviewer-b roots and private
namespaces. It pins the fixed v4 implementation, local-action runtime, primary
sources, policies, nonpaper classifications and paper exclusions. Nested prefix,
endpoint, bridge and role-policy sources belong to that frozen primary set.
They cannot enter through later authored artifacts.

The late `edgemech-scientific-review-case-binding/v1` record binds the actual
reviewer identity/model/session/exposure, complete review, sidecar, anchors,
validation-only registration and exact additional authored inputs. Its raw hash
is separate from the expected canonical object hashes inside it. Its source
union must be complete, unique and disjoint from frozen primary inputs.
The caller remains responsible for independent review and actual native-session
observation; a supplied identity string or digest does not establish either.
Whole v4 validation and post-replay source/runtime/Git checks are required before
the helper returns. The return keeps the original validation result and separate
proof/context source mappings, with admission and scientific credits unchanged.

## Scope and later integration

The original ten cases, all six axes, twenty initial canonical pairs, separate
ten final drafts and scientific thresholds remain unchanged. Missing or failed
slots remain visible. One complete case does not satisfy a complete initial
seal, and final drafts are not ten additional canonical SAVEs.

A completed excluded local canary already established one shared SAVE followed
by persisted whole-review readback. Its actual execution receipt SHA256 is
`6b6f46b341d722cee12b88240db62902c59c6ec06b695d72d4a23cf638c5a46b`;
independent readback SHA256 is
`9cf103f53dda9943731769e3bdae43c8760dd5b084d30ea6a182e68d19567da2`.
This is engineering evidence, not a blind scientific vote, same-clone readiness
for new reviewers, or calibration/production credit.

The separate package229 data proposal is prospective: no successor package has
been frozen by it. Existing neutral-source compiler, presentation and package
mechanisms remain the intended route. Historical exposed reviews, selected
proofs and canary controls must not become independent-reviewer answers.
Formal calibration still requires the complete frozen, reviewed package and
actual unexposed reviewers. Source preparation can advance independently.

Later work must carry the same explicit profile/binding through authoring,
complete-ten seal/check, readiness, pair replay and final citation accounting.
Until that integration is reviewed and exercised, the old lifecycle remains
the old lifecycle; this helper alone does not enable dispatch.

## Validation

Use synthetic inputs only for this slice. Focused controls cover valid external
bindings, wrong or self-authorized digests, changed source/runtime/protocol,
whole-review drift, unsupported profiles and honest result/failure retention.
Subsequent lifecycle tests must exercise faithful six-axis authoring, all ten
cases/sixty assessments, complete proof/context mapping and unchanged legacy
behavior. No retained
scientific case replay, source acquisition, quotation selection, native SAVE
or worker dispatch is part of this implementation slice.

The frozen 687-file source snapshot passed 3,408 tests in 538.71 seconds,
the sixteen-file contract check, lint, offline build and archive readback.
Focused validation passed 66 tests. Two preserved-source negative runs exposed
seven missing-guard failures and each passed a valid control; these expected
failures remain recorded as failures. Independent final readback confirmed the
exact source, canonical files, installed shared dependency and archives.

The helper and tests are unchanged from that snapshot. This final prose update
and the hash-only [validation record](../../scripts/adhoc/provenance/scientific-review-binding-20261201/validation.json)
are later reporting changes; neither plan document is included in the wheel or
sdist. These checks establish this fixed binding/validation foundation only.
Authoring, complete-ten sealing and later lifecycle consumers still require the
separate integration described above; no scientific or native admission follows.
The next slice is pending v4 authoring and complete-ten typed sealing, with late
authorizations supplied by a separately reviewed caller rather than the author.
