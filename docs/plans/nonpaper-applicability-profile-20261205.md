# Nonpaper applicability profile candidate

Protocol identifier: `edgemech-nonpaper-applicability/20261205-v1-candidate`.

This is an isolated implementation candidate, not a registered campaign protocol,
scientific approval, runtime admission, or authorization to run a native review.

## Semantic change

The distinct review profile
`edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1`
allows a literature assessment of `NOT_APPLICABLE` to retain its truthful links to
already validated nonpaper inspection context. The assessment may have no links,
or its linked IDs must all belong exclusively to the validated nonpaper partition:
kind `nonpaper_inspection_context`, scope `context`, eligibility `none`, and
boolean `proof_verified: false`.

This structural condition does not determine whether the author's applicability
judgment is scientifically justified. It does not authorize removing inconvenient
links or changing an author's category. A synchronized rewrite can satisfy
correspondence checks while changing meaning; scientific authorship and independent
review must assess that separately.

The original base and union review profiles retain their behavior. In particular,
both still reject linked context for `NOT_APPLICABLE`. The new profile inherits
the existing union `UNAVAILABLE` rule. `UNASSESSED`, completed-review restrictions,
all other literature categories, and the other five assessment axes are unchanged.

## Preserved boundaries

The full adapter still validates the shared review schema, exact source bytes,
proof/context/canonical/caller partition, provenance, timestamps, and known-paper
exclusions before applying the categorical rule. No paper proof, including a
nondirectional context-scope paper, can be concealed as inapplicable or unavailable
literature. Mixed proof/context links are rejected by the same partition predicate.

Context is never a literal paper, source-report witness, qualified authority,
structural proof, or original packet proof. It adds no verified quote, scientific
approval, graph admission, calibration, or production credit. Existing directional
support/refutation, conflict, partial-evidence and NO_MATCH predicates are unchanged.

Assessment, dimension, catalog and finding correspondence remains mandatory.
The pinned shared schema retains the minimum of one evidence ID and one target ID
per finding. No shared schema or threshold is modified.

## Explicit identity bindings

| Layer | New candidate identity |
| --- | --- |
| Review | `edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1` |
| Adapter runtime | `edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-extension/v1-candidate` |
| Caller anchors | `edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-caller-anchors/v1-candidate` |
| Local action | `edgemech-occurrence-local-role-union-nonpaper-applicability-actions/v1-candidate` |
| Local registration | `edgemech-occurrence-local-role-union-nonpaper-applicability-action-binding/v1-candidate` |
| Local runtime | `edgemech-occurrence-local-role-union-nonpaper-applicability-action-runtime/v1-candidate` |
| Author CLI alias | `v4-union-nonpaper-applicability-context-pending` |

The new profile deliberately maps to the retained v3 union semantics and retains
all union anchor fields and the role-union qualification policy. Binding,
author CLI, local-action CLI and sealer dispatch recognize only explicit supported
names. Exact review, selector, runtime, package, sidecar, anchors, protocol and
registration equality checks remain in force.

Runtime manifests observe the isolated implementation bytes. They must receive new
hashes; an original runtime hash cannot attest these new bytes. Original pinned
runtime files and old scientific artifacts remain at their original locations.

## Verification and later qualification

The synthetic regression suite covers old/new profile isolation; complete adapter
replay with zero/one/multiple nonpaper contexts; paper and mixed negatives; literal
proof requirements; other axes; malformed classifications, partitions and provenance;
known-paper exclusions; applicability links; finding cardinality; stale or mismatched
bindings; and explicit author/local/sealer routing.

Engineering verification is complete for the unchanged implementation and tests:
424 focused tests passed, followed by a complete clean-root run with 4,036 passed,
one skipped, and 52 passing subtests. Both unchanged inventory tests passed in the
clean root. Contract verification, repository lint, and the offline wheel/sdist
build also passed. Independent source review found no blocking issue; the final
validation record and this documentation update receive a separate evidence review.

The original complete run remains a failed result: one failed, 4,035 passed, one
skipped, and 52 passing subtests. The strict inventory test encountered symlinks in
retained early synthetic fixtures. Those fixtures and the refusal remain intact.
The reviewed clean test root used the same eight candidate files, all 126 test
files, and four configuration files, with new fixtures and caches outside the
source tree. No test was skipped or weakened to address that refusal. Build logs
retain their warnings and ordinary generated packaging metadata separately.

Only this design note and its provenance record changed after the successful
suite; all six implementation/test files retain their tested hashes. The public
provenance records exact receipt and producer hashes without operational paths or
identities. These engineering checks do not grant native or scientific admission.

The code does not register a campaign selector, evidence package, operational
registration, recipient task, quote grant, or native invocation. Later qualification
must bind the exact reviewed code/runtime and a separately identified protocol/
package lineage, preserve original failed inputs and author history, and use a
separately authorized production-path canary with persisted-artifact readback.
Tests do not substitute for that canary or provide a scientific vote. No failed
validation is retrospectively converted to success.

