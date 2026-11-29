# Case-bound source context presentations

Issues #220 and #228; prospective implementation, 2026-11-29 UTC.
The accepted presentation contract can reconstruct a catalogue envelope and an
owner-method result. It cannot represent the remaining structured assay context
or plain-text functional database context. This candidate extends the maintained
native projection/replay path on a separate source branch. It leaves accepted
delivery bytes, original evidence, canonical reviews and calibration gates intact.

The actual dependency base is PR256 commit
`eec2e1a687bf33920bd90ab719bd5f01da0cbb3f`. The fresh tree preserves every
canonical pair in that base: seven pairs/fourteen files, with an empty base diff
and an ignored-inclusive path readback. Final candidate preservation, privacy,
independent source/test review and exact published-head checks remain required.

Two explicit profiles are proposed, without caller-selected fields or ranges:

- `api20e-citrate-context/v1` retains the complete API 20E kit, every kit's
  metadata and every exact-name CIT well, and every metabolite whose name
  contains `citrat` (case-insensitive lexical selection). This includes the
  separate source identifiers, spelling variants and counts; it asserts no
  chemical equivalence or observed strain phenotype. Every unselected well or
  metabolite remains represented by its original JSON pointer and value digest.
  Unknown root/kit structures, ambiguous kit identity and malformed typed
  members fail. Original numeric tokens and all selected values are unchanged.
- `faprotax-sulfur-context/v1` retains the complete original preamble (including
  license, format and set-operation instructions), and the contiguous complete
  context from `sulfate_respiration` through `respiration_of_sulfur_compounds`.
  The required sulfur, sulfite, thiosulfate and broader definitions must occur
  once in order within the selected interval. All intermediate text survives.
  Selected set-operation references must have prior definitions inside the
  context; unresolved dependencies fail rather than disappearing. Exact UTF-8
  byte intervals, line locators and complementary omitted-byte hashes expose
  the retained extent. This is an explicitly partial text view, never JATS,
  an abstract, a complete database, a phenotype result or historical execution.

The text profile needs an explicit locator/omission encoding in the existing
native descriptor and reviewer directory; byte ranges must not masquerade as
JSON pointers. Native reconstruction must reject tampered content, bounds,
omissions, source/group/case identity or self-consistently rehashed metadata.
Old profile outputs retain their exact previous semantics. No source is executed.

The maintained delivery helper also gains a distinct `--render-context` action.
An exact private specification binds its clean committed runtime head, explicit
canonical owned source root, relative source path/hash and enumerated mode.
It reads bounded nonblocking regular inputs, reconstructs and revalidates the
view, repeats source/specification/runtime checks, and emits only the final JSON
bytes to stdout. It reserves no output or delivery. The existing audit retains
the actual invocation, terminal outcome and stdout bytes. Private source-root
bindings never belong in public provenance. A rendered payload still needs its
own independent exact-content/input/runtime review before any delivery or package.

The metadata inventory, original IDs/roles/versions/case associations and shared
byte groups remain unchanged. Projection coverage supplies navigation only;
content sufficiency, exposure, independent evidence, source fidelity, paper proof
and actual scientific readiness remain separate. All bodies stay private.
The proposed lexical metabolite selection is deliberately not an ontology
crosswalk: differing source identifiers must remain visible for later assessment.

Synthetic fixtures cover complete context and contrary members, exact
numbers/Unicode/newlines, missing or duplicated anchors, malformed structures,
omitted relevant context, external/forward set dependencies, changed source/payload,
alias and case preservation, and native compose/validate/delivery integration.
Coordinator focused tests passed207; the independent four-file run also passed207.
The final complete suite passed2267 tests in420.76s, exit0. All16 pinned contracts,
repository lint, offline wheel/source builds and actual-base canonical validation
passed. The initial missing fixture-parent attempt is retained separately from
its successful successors; no source gate was relaxed. Source/test bytes remained
unchanged through these checks and the independent source/content review.

Independent review found no blocking source, privacy or proposed-selection defect.
It inspected every selected API20E/CIT/citrat object and the complete FAPROTAX
preamble and selected sulfur interval, with explicit partial-source limits.
Differing identifiers remain source assertions; referenced papers were not thereby
inspected. The sanitized provenance index records exact source/result hashes.
Final narrative/provenance and exact public-head review remain separate gates.
No live view generation/delivery,
source freeze, package assembly, reviewer launch, SAVE or scoring is authorized
by this implementation plan. Any actual input/runtime transition has its own
retained exact review boundary. No merge or release.
