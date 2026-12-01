# Biolink declared prefix context candidate (2026-12-01)

Issues: [220](https://github.com/CultureBotAI/EdgeMech/issues/220),
[228](https://github.com/CultureBotAI/EdgeMech/issues/228),
[267](https://github.com/CultureBotAI/EdgeMech/issues/267).

The retained Biolink source explicitly declares ordered external prefix maps.
The preceding local-only candidate refused an undeclared prefix before returning
a fact; definition extraction did not run. That refusal remains historical
evidence. This successor implements an explicit, independently pinned context
input rather than loading ambient installed maps.

## Exact interface

The existing `replay_candidate(raw, descriptor)` and
`extract_definition_candidate(raw, descriptor)` remain local-only. They receive
no context argument, retain their existing profiles, and do not inherit maps.

New entry points are `replay_biolink_prefix_candidate` and
`extract_biolink_prefix_definition`. Each accepts raw model bytes, its closed
descriptor, and keyword-only `prefix_context_raw`,
`expected_prefix_context_sha256`, and `prefix_map_bytes`.
The last argument is an exact ordered tuple of complete raw map bytes. The
expected context digest comes from the separately reviewed caller; the
implementation does not adopt a submitted digest as authority.

Fact and definition descriptors use distinct prefix-context candidate profiles,
with their previous field/selector shapes. They only support their existing
Biolink formats. The closed JSON context manifest contains exactly:

- `profile: edgemech-biolink-prefix-context/v1`
- `input_sha256`: the unchanged complete raw model digest
- `version: {kind: embedded, value: ...}`
- `policy: declared-maps-first-wins-local-override/v1`
- `maps`: an ordered list of `{name, sha256}`

Supported map names are the explicitly bounded registry names
`obo_context`, `idot_context`, `monarch_context`, and `semweb_context`.
The source's declared list must match the manifest exactly, with distinct names
and no missing or additional raw tuple elements. Every complete raw-map digest
is verified before derivation. Package versions and installed consumer-source
hashes remain separately reviewed provenance, not a claim about the historical
publisher runtime or graph-generating release.

## Namespace semantics and unchanged boundaries

Each map is a strict duplicate-free JSON object with only an `@context` object
of bounded scalar string entries. This narrow candidate supports ASCII prefix
keys. Non-ASCII map keys are explicitly unsupported. The supported key pattern
is the pinned consumer's ASCII subset (including its `%`, `(` and `)` tail
characters), not a claim of general XML NCName conformance. The special `_`
blank-node namespace refuses because it has a separate consumer behavior.
The default empty entry and invalid keys remain in accounting but do not become
resolvable prefixes. Complete raw map hashes remain bound.

Maps are processed in their declared order. The first case-insensitive prefix
key wins; explicit source-local declarations are assigned afterward. The
policy uses the pinned consumer's lower-case key comparison while retaining
every original key, entity string and exact namespace URI bytes. It performs
no URI, HTTP/HTTPS, slash, escaping, or category-ID normalization. Ambiguous
case-equivalent local declarations are refused instead of silently selecting a
last local declaration.

Existing local prefix syntax, HTTP(S) validation, explicit default prefix and
exact canonical Biolink namespace checks remain strict. External map entries
with unsupported namespaces, including unused FTP entries, remain accounted
for. Referencing such a namespace from any entity refuses. An unsupported
unrelated entity is not skipped.

Every slot/class record still resolves its identity. Only records matching the
requested canonical identity enter the uniqueness check. This is the existing
contract: resolved unrelated aliases are not a new ambiguity of the requested
entity. Explicit class/slot URI precedence, name/schema guards, numeric enums,
duplicate keys, version, selected fields, and definition selector equality
remain intact.

Both new results expose the same context digest, ordered map identities,
complete entry/precedence accounting and resolved-prefix use. Raw source,
descriptor and context embedded versions must agree. Definitions retain the
existing selected/direct-context extent and external-reference limits.

## Scope and controls

This is a prospective pure candidate, not a registered native protocol,
qualification, source-origin authentication, complete semantic review, or
scientific approval. It does not change v1/v2 CLI, canonical serialization,
paper/DOI/literal proofs, source-wide quote allocations or original judgments.
It does not import a map consumer, perform network or filesystem discovery,
or write from replay functions. Source/runtime hashes are disk observations,
not process attestation.

Synthetic controls cover exact positive fact/definition context equality;
old local-only refusal; changed model/map/manifest/pin/order/version;
tuple truncation; malformed or duplicate JSON; unknown map and namespace;
first-wins versus last-wins; source-local override; invalid/default/unused FTP
accounting; used FTP refusal even in an unrelated record; exact Biolink binding;
selected aliases and cross-kind collisions; valid unrelated duplicate identities;
and unchanged selector/field semantics. Fresh-process predecessor and
guard-removal contrasts retain both failures and valid controls.

Focused validation completed with 331 passing tests and lint success. Eight
fresh-process contrasts retained their exact sources and outputs. The unchanged
predecessor lacks the two new interfaces (two expected AttributeErrors, one old
slot control passed). Removing the independent context pin, map digest, map
order, used-namespace and selected-uniqueness guards each caused one expected
refusal test to fail with DID NOT RAISE. Reversing first-wins behavior and omitting
the local override each caused an exact-namespace assertion failure. Each of
these seven contrasts retained two passing controls.

The first frozen contrast run remains preserved. Its uniqueness fixture lacked
the selected fact, so the mutant refused for that different reason and produced
a regex mismatch; it did not establish removal of the uniqueness refusal. Its
precedence and override checks stopped at missing key spelling (StopIteration).
Independent review identified the inaccurate failure labels. The corrected
synthetic alias carries the same selected fact, and namespace comparisons select
the prefix case-insensitively before asserting exact URI bytes. The separately
named successor reran the 331 focused tests and all eight contrasts; production
parser code was unchanged. No earlier stream or result was restamped.

The required final complete suite, contracts and offline distribution readback
remain pending on the frozen candidate. Test state stays outside source
inventories, with nonempty synthetic package initializer files. No retained
real-source replay is authorized by this plan alone.

