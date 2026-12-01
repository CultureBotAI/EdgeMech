# Biolink canonical identity source successor

Issues: #220 (scientific contract), #228 (executed-source provenance), #267
(authoring repair). Date: 2026-12-01. This is an offline source candidate.

The predecessor matches both class and slot mapping keys by replacing spaces
with underscores. This cannot select the original `biolink:BiologicalProcess`
class. The successor resolves one exact local class or slot using explicit
source namespace declarations and the separately inspected LinkML 1.12.1
formatting rules. It preserves the original requested identifier.

Classes join words with initial capitals while preserving acronym case.
Slots replace whitespace and hyphens with underscores; class hyphens are not
rewritten. Explicit `class_uri` or `slot_uri` takes precedence over a generated
identity. Supported CURIEs and HTTP(S) IRIs compare after local prefix expansion,
without URL normalization. All matches across both collections participate in
the uniqueness check. Explicit names differing from their mapping keys and
nonlocal defining schemas refuse.

The original Biolink prefix must name exactly
`https://w3id.org/biolink/vocab/`. Other declared prefixes may alias that exact
namespace. Missing namespaces, malformed or unsupported prefix declarations,
and attempts to rebind the Biolink prefix refuse; no default is invented.
During preliminary review, Root identified that resolving both sides through an
arbitrarily rebound prefix would violate this invariant. Initial focused source
and its 258-pass receipt were preserved before adding the explicit namespace
guard and contrasts. That initial result is historical, not the final candidate.

The fact and definition readers share one resolver returning collection, exact
mapping key and record. A definition selector must match that exact pair, even
when another record has an identical description. Allowed fact output fields
are unchanged. Full selected definition and existing required context remain
bound; source hashes, embedded version, duplicate YAML keys, confined integer
enum keys, alias and context restrictions remain in force.

This bounded reader does not resolve imported schemas or implement general
LinkML inheritance. Local `from_schema` is supported only when it exactly
matches the source's absolute schema ID. Unsupported identity shapes refuse.
`id_prefixes` does not establish class membership or exclusion. Namespace
resolution establishes source identity selection, not source origin or
scientific category fit.

The isolated branch imports seventeen exact predecessor module/test files.
All imported bytes have private beforeimages. The repair changes two modules,
their two tests and one composition test's synthetic namespace headers, and adds
this plan and a fresh-process contrast helper. The original candidate193, RDF
source tree, METPO input/caller, native reducers and shared contracts stay fixed.
The extra composition-fixture change supplies explicit source declarations; it
does not relax a runtime guard.

Validation uses synthetic data only: class and slot positive controls,
canonical-name/URI ambiguity, explicit URI precedence, namespace/name/schema
refusals, exact definition selectors and retained source/context/version checks.
Fresh-process contrasts execute the preserved predecessor and selectively remove
successor guards with valid controls. Focused validation precedes final source
review; the coordinator owns the required complete final suite. Actual outcomes
and executed byte pins are retained in separately named private receipts.

Changed parser hashes require a separately reviewed successor runtime and
registration before real input use. Disk-source/resource hashes and dependency
versions are observations, not loaded-code or process attestation. No actual
authority parser replay, qualification, native proof, canonical SAVE, source
acquisition, quota reset or publication is performed by this unit. Scientific
approval remains false; calibration and production credit remain zero. Existing
paper requirements, source-wide quotation ledgers, exposure and all prior
failures remain unchanged.

Independent pre-acceptance finding BIOLINK209-SLOT-FORMATTING-001 identified a
comma/whitespace ordering mismatch. The initial 262-pass candidate and its six
contrast outcomes are preserved separately. The corrected slot formatter
substitutes whitespace before removing commas, so `capable , of` retains
`capable__of`; distinct canonical records do not collapse. Three regressions
contrast the exact preserved predecessor with valid class/slot/definition
controls. This correction changes no class formatting or scientific contract.
