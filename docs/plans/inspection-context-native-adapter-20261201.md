# Prospective inspection-context adapter

Issues: [220](https://github.com/CultureBotAI/EdgeMech/issues/220),
[228](https://github.com/CultureBotAI/EdgeMech/issues/228),
[267](https://github.com/CultureBotAI/EdgeMech/issues/267).

The canonical review can retain inspected sources whose relevance does not
constitute a replayed proof. The current v3 profile requires a proof for every
canonical evidence item and requires no linked papers for `NO_MATCH`. A separate
v4 candidate will preserve the original review, all applicability/finding links,
and the unchanged shared schema while distinguishing nonpaper inspection from
proof. This is prospective engineering, not scientific or native admission.

The adapter will call v3's complete proof replay explicitly on a proof-only
evidence view. Its caller anchors still bind the full original review digest and
all source inputs before that view is made. The v3 runtime remains independently
checked, with a separate adapter runtime extension. v3 source and globals remain
unchanged. The small categorical reducer is a named successor because v3's
paper-only/empty-NO_MATCH conditions cannot express the additional distinction;
authority capability checks and source-report role checks are reused directly.

An externally pinned catalog classifies a closed set of nonpaper inputs and
preserves their source review, original support/summary, inspection extent,
observations, inferences, limitations, exposure and timestamps. Exact caller
classification pins are required. Proof and inspection IDs are disjoint and
their union is every canonical evidence ID. Inspection entries grant no biology,
literature, identity, definition, modeling, source-report or packet capability.
They are counted separately from verified proofs and quotes. Integrity checking
does not establish that an authored inspection statement is scientifically true.

Known inspection times use the existing shared UTC-Z timestamp validator with
one to six fractional digits. Unsupported precision is rejected, not truncated.
An unknown historical inspection time is explicitly null with a required pinned
`inspection_time_basis`; acquisition or current authoring time cannot replace it.
The initial direct timestamp comparison and its retained focused executions are
preserved as finding `INSPECTION224-TIMESTAMP-PRECISION-001`.

Papers cannot use the inspection partition. Known raw representations, reference
aliases and DOI/PMID/PMCID identities are excluded; caller recognition of source
classification remains necessary for arbitrary unclassified material. A paper
used under `NO_MATCH` still needs the unchanged literal identity, snippet,
offset, alias-budget and claim-plus-literature checks, and must have context
scope with `context_only` or `unknown` support. No directional or partial paper
evidence is permitted under that category. Other categories retain their current
meaning. Additional context-only claim applicability may be authored where the
unchanged literal dual-axis rule requires it; no scientific judgment changes.

Focused synthetic tests and retained guard contrasts will cover complete source
and link membership, classification and paper aliases, context exclusion from
capabilities, literal paper boundaries, runtime/input drift, and existing v3
behavior. No real case, acquisition, quotation allocation, SAVE, source parser
or public publication is authorized by this plan. Full final validation follows
the frozen candidate and independent source review.

## Focused evidence

The corrected candidate passed 101 synthetic tests in 11.48 seconds. Nine fresh
process contrasts each removed one guard and produced one expected
`DID NOT RAISE` test failure with a passing control. They cover caller source
classification, paper raw aliases, applicability links, model capabilities,
`NO_MATCH`, full-review self-restamping, inspection provenance, complete ID
membership, and timestamp truncation. The unchanged control set passed ten
tests. These are synthetic guard checks, not scientific-source replay.

Earlier attempts remain retained: the first run passed 87 tests with two fixture
construction failures; the second passed 90 with five fixture failures. A third
run passed 95 before the timestamp precision defect was identified. The fixture
repairs supplied required finding ownership/disposition and policy context and
removed empty identifier placeholders; they did not weaken production guards.
An initial lint check of the new contrast helper found only import ordering,
which was corrected separately. The subsequent complete suite passed 3,270 tests
in 472.79 seconds. All sixteen contracts, repository lint, offline builds and
archive readback passed. [Final validation](../validation/inspection-context-20261201.md)
records actual receipts and preservation limits separately from these focused results.
