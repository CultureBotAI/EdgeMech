# Explicit evidence presentation for scientific packages

Issues #220 and #228. Base:8b45290866b41c837544b28927bd65e28065e070.
The source manifest's original evidence identities and hashes must remain fixed
when a reviewer receives an inspected projection that omits operational metadata.
The accepted source-input freeze and all historical packages remain unchanged.

Implement strict replay of the two reviewed JSON projections: a catalogue
extraction's complete structured results and failure list, and a bounded source-
method result with only the private executable locator omitted. Retain all
scientific values, units, limitations, contrary content and version provenance.
Reject duplicate keys, nonfinite values, changed types/numeric representations,
unsupported envelopes and any additional content deletion or substitution.

Independent design review selected an ID-preserving presentation contract.
Preserve each original evidence-ID/path/hash binding and add a separately bound
presentation file and replay receipt. Never silently move an ID
to different bytes, weaken unique-binding checks or treat arbitrary metadata as
approval. Enforce exact source/view/producer pins and replay before writes and
at native plan/readback boundaries. Preserve aliases and source-wide accounting.

The first implementation increment contains the lossless projection checker and
a deterministic, read-only receipt/directory constructor and validator. The
receipt binds the exact original v1 manifest, co-located implementation bytes,
complete original file tuples and case memberships, the two enumerated modes,
all omission digests, and byte-alias groups. Visible files have no evidence IDs.
The directory is fully reconstructed and contains no omitted operational values.
It preserves literal source versions, which are not structural identifiers.

The candidate uses a distinct v2 round-manifest and build-specification
discriminator. Legacy packages cannot carry presentation fields or roles.
The same validator now runs at round freeze/verify, initial-builder
pre-reservation and readback, invocation entry/readback, and subsequent phase
preservation. Both new helpers belong to the observed runtime closure. Generic
round reads retain legitimate empty stderr while using bounded nonblocking
regular-file handles. Do not treat component tests as native integration
acceptance. An exact source manifest/build-spec or
invocation pin supplies the external trust anchor; no internally consistent
replacement of an entire trust chain is self-authenticating.

Independent component review found that a projected original could remain
visible through an unselected byte alias. The repaired boundary requires every
raw source-group copy to remain coordinator-only, independent of its role or
case association. Visible members also receive exact-byte replay. Retain alias
IDs and versions; hidden case-linked aliases still need explicit presentation
coverage before a complete plan can pass. Three new negative tests reproduce
the pre-fix gap, with hidden/shared-view and distinct-source positive controls.

The native synthetic path covers initial assembly, complete later-phase lineage,
original evidence bindings, generated navigation, pre-reservation refusal and
post-reservation failure preservation. The complete suite passed2,163tests and
independent source review passed246affected tests, closing the alias finding
for the exact successor. Final narrative/build/publication evidence is recorded
separately. Source review does not authorize an actual runtime/input transition
or scientific operation.

Keep the existing packet projection and scientific thresholds unchanged. These
are evidence presentation checks, not new paper formats, proof admission,
scientific verdicts, blinding certification or authority to launch reviewers.
Any later package/runtime transition requires its own exact reviewed plan.

Use synthetic regression tests for content loss, type/precision changes,
duplicate bindings, stale inputs and mutation refusal before reservation. Run
the complete final suite, lint, contracts, actual-base canonical preservation and
offline builds, followed by independent source/privacy and exact-head review.
Keep full original bodies and operational mappings private. Public provenance
contains only sanitized source/test/result hashes. No live package, provider,
source-freeze repetition, scientific SAVE/scoring, merge or release is included.
