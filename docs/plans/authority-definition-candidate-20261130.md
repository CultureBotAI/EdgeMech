# Definition-field and direct-context candidate — 2026-11-30

Status: offline195 candidate, **PROPOSED_UNREGISTERED**, no native admission.
Owner: existing source owner, `campaign/science-authority-protocol-20261130`.
Issues: #220 (calibration semantics), #228 (producer provenance), #267 (authoring).

## Purpose and immutable predecessors

This is a separate source-field extraction and registration composition. It does
not alter the frozen193 fact replayer, frozen194 binding adapter, their tests or
the existing native occurrence-review/schema/CLI. Fact module193 is
`8304d96fa0fbe68a53e5f4d1ae33bd1f4829c99f52b0bb086770d5674e97bbe6`;
binding module194 is
`1ccfb310812b0c30682c7e6832f8fbcf4bc46cc94b375c2263b25208e8199f85`.

Inputs are exact retained bytes, an entity/version-bound structural selector,
the unchanged194 caller-derived original packet/source-instance closure and
authored explanation, and a separately pinned195 registration. Outputs are
computed definition-field and context facts/digests, preserved explanation and
explicit candidate limits. The pure API performs no filesystem/network I/O.

## Actual mechanical boundary

`extract_definition_candidate(raw, descriptor)` supports only:

- `obo_definition`: one selected `[Term]` identified by its exact original ID,
  one nonempty `def` string, mandatory xref list and optional modifier list.
  Quoted strings accept JSON-compatible escapes only; unsupported OBO forms are
  refused. Xref IDs, optional descriptive-string fingerprints and modifiers are
  retained, with duplicates and trailing syntax refused. A modifier's URI/CURIE
  remains an uninspected external reference. The whole selected stanza, all its
  fields, complete direct `is_a` parent stanzas and header are fingerprinted from
  independently selected source content. The selected term cannot borrow a
  parent's definition. Missing direct parents are refused.
- `biolink_description`: one explicit `slots` or `classes` key and nonempty
  scalar string `description`. The exact original entity must match193's existing
  key representation; there is no new class-name/CURIE alias bridge. The193
  duplicate-key, integer-enum confinement/collision, cycle and entity guards are
  reused, not replaced by a permissive loader. Full selected node, direct parent,
  mixins, forward/reverse inverse, domain/range nodes and every selected mapping
  list are independently derived. Missing required nodes, nonstring description,
  ambiguous keys or malformed mappings are refused. Mapping targets remain
  uninspected external references.

The closed descriptor contains exactly `profile, format, input_sha256, entity,
version, selector`. Profile is `edgemech-authority-definition-candidate/v0`.
Version is the exact inspected embedded release, never the original generating
version. Selector contains exactly `collection, key, field`.

The result computes decoded definition length and SHA256, exact lexical field
SHA256, complete selected/context record fingerprints and typed reference facts.
It does **not** return source definition prose. Parsing the actual selected field
and deriving context distinguishes this boundary from accepting an opaque hash.
Nevertheless field replay does not mechanically prove semantic completeness,
interpretation, source origin, authorship or independence. No result should be
described as a complete definition witness solely because the field exists.

An independently identified preliminary alias-span defect is preserved in the
private beforeimage: YAML composition can place an alias node's marks at an
earlier anchor.195 therefore refuses YAML alias events explicitly; anchor/site
provenance is unsupported, including otherwise valid aliases outside the selected
node.193's behavior is unchanged. Synthetic mapping, description and required-node
alias controls protect this distinction; selector types are checked before use.

## Closed registration composition

`bind_definition_candidate` first verifies the separately supplied195 registration
digest. Its fields are exactly `profile, registration_id, status,
binding_registration_sha256, binding_sidecar_sha256, descriptor, expected_replay,
semantic_coverage`. Registration profile is
`edgemech-authority-definition-registration-candidate/v0`; status is always
PROPOSED_UNREGISTERED and semantic coverage REQUIRES_INDEPENDENT_REVIEW.

It calls unchanged194 `bind_authority_proof_candidate` with exact predecessor
registration bytes, independent digest, caller-derived packet binding and sidecar.
This preserves subject/predicate/relation/object distinctions, semantic roles,
support/scope/axes, source reference/version and independently authored explanation
pins. The source-instance exclusion includes packet wrappers, all original input
bytes and every embedded source text hash. The caller still owns completeness of
that closure; a registration declaration cannot authenticate independence.

The195 descriptor must select exactly the same entity/source/version as194. The
actual complete computed replay must equal the separately pinned `expected_replay`;
omitting restrictive context or modifiers is a refusal. Expected digests must
come from independently approved immutable context, not from an untrusted proof's
self-declaration. The adapter does not authenticate a registry or semantic review.

The returned explanation is the unchanged194-authored explanation. Result status
is CANDIDATE_DEFINITION_REPLAY_ONLY, with one replayed definition field and zero
verified literal quotes. Complete identity/definition, origin/authorship/registry
authentication, native admission and scientific approval remain false; calibration
and production credits remain zero. The existing194 definition-coverage value
remains UNSUPPORTED:195 adds field/context replay, not a definition-role admission.

## Precise remaining coverage and integration

This unit does not support RO/RDF/XML or taxonomy/XML, resolve external mappings,
traverse an entire ontology inference/inheritance closure, or substitute a category
definition for the original exact taxon. Direct context is explicitly bounded;
it cannot be called complete ontology semantics. A reviewed NCBI representation,
separate taxon/category bridge and distinct RO-relation/Biolink-predicate witnesses
remain separate source-owner tasks. Inspected releases do not recover historical
generating versions or authenticate acquisition origins.

A later reviewed semantic-coverage registration must establish adequate inspected
meaning and context for each exact original witness role. Only then may a separately
reviewed/pinned shared CLAW contract and native profile integrate the representation.
Native v1 remains literal-quote based and rejects this candidate. Integration must
retain independent source-report role coverage, conflict rules, six axes, accurate
quote-versus-field counts and append-only canonical save/readback.

Paper DOI/PMID/PMCID, supported paper kinds, literal snippets/offsets/extractors,
source-wide allocations, alias and failed-attempt reservations remain unchanged.
Zero emitted source prose or zero structural quotes is not a license exemption,
new quotation capacity or aggregate-ledger approval. Source licenses/attribution
and any later publication of selected content remain separately applicable.

## Validation scope

Synthetic focused controls cover positive field/context replay, valid numeric enum,
wrong entity/version, duplicate or absent definition, full restrictive-context
drift/omission, xref/modifier preservation, parent/category substitution,
source-instance copies and attempted paper/XML/admission relabeling. The separate
`scripts/adhoc/contrast_authority_definition_candidate_20261130.py` preserves a
mutant before a fresh-process contrast that removes only required-replay equality.
Source/test pins and the frozen193/194 predecessors are checked before import.

The actual focused command passed183 tests in0.13s:118 unchanged193/194 controls
and65 new195 controls. Lint passed. The separately preserved fresh-process mutant
produced three meaningful DID NOT RAISE failures for omitted OBO/Biolink required
context and omitted modifiers; both valid format controls passed (60 deselected).
Its exit1 and full streams remain evidence, not a failed live scientific attempt.
The mutant does not alter the working implementation or frozen predecessors.

All receipts use the unchanged maintained audit, with unique195 private leaves.
The four initial files were preserved before alias correction; a failed patch
context match made no changes and its successful successor remains in native
history. No real source replay, native validation/SAVE, acquisition, schema
registration, full-suite completion, publication or formal A/B admission is
claimed by this plan. Root owns final complete-suite validation and independent
review after this freeze.
