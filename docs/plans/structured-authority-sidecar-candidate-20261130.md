# Structured authority sidecar binding candidate — 2026-11-30

Status: **offline candidate; not a registered/native proof protocol**.
Issues: #220 (scientific calibration), #228 (producer provenance), #267 (authoring).
Owner: existing source owner on `campaign/science-authority-protocol-20261130`.
This document specifies a candidate syntax and mechanical binding boundary. It
does not install or replace any shared CLAW artifact schema.

## Purpose and predecessor

`authority_proof_candidate.bind_authority_proof_candidate` consumes retained
source bytes, exact registration bytes plus a separately supplied expected
registration SHA256, a caller-derived packet binding and an authored sidecar. It
returns a candidate-only mechanical result. It has no file/network access, CLI,
native occurrence profile registration, canonical save or ledger mutation.

The copied fact replayer is unchanged candidate193 module
`8304d96fa0fbe68a53e5f4d1ae33bd1f4829c99f52b0bb086770d5674e97bbe6`.
Its copied tests are unchanged
`c61d8346c8e41d6eaab3605921d17bdd63c53728860e6f8c15938bbba1deb456`.
Those parser bytes do not acquire native admission through this adapter. The
existing occurrence-review v1 implementation and installed CLAW schema are
unchanged.

## Closed candidate contract

All described objects have exactly the listed fields. Unknown fields, duplicate
registration JSON keys, nonfinite registration constants and missing bindings
are refused. Registration is bounded to128KiB and source bytes retain the
replayer's16MiB limit.

The caller supplies `packet_binding` containing `occurrence_id`,
`original_fields` (exact subject/predicate/relation/object IDs), and `source_instances`.
Predicate and relation remain distinct source fields and identifiers; neither is
silently substituted for the other. The whole four-field map stays pinned.
Each source-instance entry has a role, precise locator and SHA256. The supported
boundary requires one packet entry, at least one original packet-input entry and
at least one embedded-source-text entry. The caller must derive the **complete**
closure from the validated/pinned packet: all original input bytes and all
`source_records[].text` UTF-8 bytes without normalization, in addition to the
packet wrapper. The original text remains a source instance when copied into a
different wrapper or source file. Identical content at distinct locators remains
separately listed. This pure adapter compares the supplied closure against the
pinned registration and rejects source hashes in that closure; it cannot itself
prove that the caller enumerated every actual packet member.

Registration profile:
`edgemech-authority-witness-registration-candidate/v0`.

| Registration fields | Constraint |
| --- | --- |
| `profile, registration_id, status` | Exact profile; status PROPOSED_UNREGISTERED. |
| `packet_binding` | Exact caller binding, including original roles and ordered source-instance closure. |
| `source` | Exact identity, reference, SHA256, supported format and version kind/value. |
| `entity, original_field, original_role` | Exact selected entity equals that original packet field ID. subject maps to subject role, object to object role, and predicate/relation each map to predicate role without aliasing their IDs. |
| `witness_role` | entity_statement or relation_statement; relation_statement requires the predicate role. |
| `allowed_facts` | Exact bounded field/value list; the sidecar cannot add or omit selected facts. |
| `version_role` | inspected_retained_release or inspected_content_snapshot, matching the actual parser's version binding. |
| `original_generating_version` | Always NOT_ESTABLISHED. No inspected current/retained release proves historical generation. |
| `definition_coverage` | Always UNSUPPORTED. No ID, parent or boolean establishes a definition. |
| `independence` | Role independent_authority_declared, nonempty basis and origin_witness_locator. This is a pinned declaration, not authenticated independence. |
| `explanation` | Author ID, independently_authored_declared authorship, and exact explanation-text digest. Authorship authentication remains external. |

Sidecar profile: `edgemech-authority-proof-candidate/v0`.

The closed sidecar contains `profile, kind, evidence_kind, evidence_id,
occurrence_id, registration_id, registration_sha256, source_identity, reference,
original_field, original_role, witness_role, version_role, definition_coverage, scope,
scope_rationale, support, axes, locator, inspected_extent, explanation, descriptor`.
Kind is authority_facts and shared evidence kind stays authority. The descriptor
is the unchanged fact replayer's closed descriptor; its entity, format, input
digest, version, facts and explanation must exactly match registration.

Scope remains exact/partial/context. Support remains
supports/refutes/partial/context_only/unknown. Candidate axes may only be claim,
relation, subject_node or object_node; literature and source_fidelity are refused.
The explanation carries author ID, declared authorship and exact text whose
digest is independently pinned by registration. Neither a v1 proof nor JATS or
EuropePMC evidence can be relabeled into this candidate.

## Honest result and remaining integration

The result preserves source/entity/role/version, selected facts, authored
explanation, support, scope, axes, locator and inspected extent. It reports
`verified_structural_facts` separately and **verified_quotes=0**. Complete
identity/definition coverage, source-origin authentication, authorship
verification, registration-authority authentication, native admission and
scientific approval remain false; calibration/production credits remain zero.

A nonempty origin locator or a separately supplied digest does not authenticate a
registration or make an unrelated source independent. Source-owner review must
supply that external evidence; the caller must bind the expected registration
digest from an approved immutable context, not trust the sidecar's own digest.
Mechanical role binding proves only the selected statement at the original ID.
It does not establish source meaning, complete definitions or a historical
generating version. No implicit CURIE/IRI expansion or alias conversion occurs;
a representation requiring a different identifier needs a separately reviewed
identifier bridge, not a substituted original field.

Definitions are intentionally **unsupported**, including complete-definition
claims and definition witness roles. The next distinct implementation unit is a
reviewed definition representation with exact version/entity/definition locators,
adequate inspected context and source/licensing/quotation treatment. It must not
turn identifier/parent matches or arbitrary text/hash assertions into complete
definition coverage.

Only after that source coverage and independent review can an exact, separately
versioned native schema/adapter/runtime successor be registered. Its integration
must preserve v1 rejection of this candidate, original source-report witness
coverage, modeling conflict rules, honest quote/fact receipt counts and canonical
append-only save/readback. The canonical authority evidence envelope already has
an optional quote field; that shape is not permission to bypass native v1's
literal replay requirement. Shared schemas/semantics remain in pinned CLAW.

Paper DOI/PMID/PMCID, inspected extent, literal snippets/offsets/extractors,
source-wide quotation allocations and alias/failed-attempt reservations are
unchanged. Zero structural verified quotes does not establish license exemption,
extra quotation capacity or completed aggregate allocation verification. No
canonical write, formal A/B admission or scientific credit follows from these
candidate checks.

## Actual offline validation

The first focused execution passed107 synthetic tests: the60 unchanged parser
regressions plus47 adapter controls. The controls include a role-bound positive,
content-snapshot/embedded-version distinction, independently supplied registration
pin, duplicate JSON keys, drift, copies at packet/input/embedded-text roles,
duplicate-content locators, missing/mismatched closure, wrong roles/entities,
generating-version and definition overclaims, wrong authorship/explanation,
literature/old-profile relabeling and unsupported admission fields. Lint passed.
Both commands used the existing maintained audit and private durable fixture/cache
paths; no real source replay or native validation occurred.

The initial107-pass source/tests/prose were preserved before the four-field
refinement. The final focused successor passed118 tests (60 parser and58 binding
controls), adding distinct predicate/relation positive cases, swapped-field-ID
refusals, semantic-role mismatches, unsupported fields and whole-map drift. The
copied parser/source bytes remain unchanged.

The separately preserved fresh-process mutation removes only the source-instance
hash exclusion. It produced three meaningful DID NOT RAISE failures for packet,
original-input and embedded-body copies, while the valid role-bound positive
passed. The exact mutant and invocation streams remain private. The maintained
helper is `scripts/adhoc/contrast_authority_proof_candidate_20261130.py`; its
inputs are explicitly pinned source/tests and an absent private output path, and
it retains exact mutant bytes without changing the working implementation. A
helper import-order lint refusal and its beforeimage are retained; the corrected
helper and final candidate pass lint. No broad suite was repeated for the mutant.

Complete-suite validation, independent exact review, publication and native
registration are not claimed here. The source owner owns those subsequent gates.
