# Exact NCBI TaxaSet declaration validation

Issues: [220](https://github.com/CultureBotAI/EdgeMech/issues/220),
[267](https://github.com/CultureBotAI/EdgeMech/issues/267), and
[228](https://github.com/CultureBotAI/EdgeMech/issues/228). Date: 2026-12-02.

The structured taxonomy fact parser accepts one exact NCBI TaxaSet PUBLIC
declaration while preserving the input bytes. The exception applies only to
the taxonomy path. Internal subsets, entity declarations, alternate declarations
and unsupported placement remain refused. The generic XML and RDF guards,
scalar checks, occurrence multiplicity, source hashes and content-snapshot
version rule remain unchanged. No DTD resolver or DTD validation is added.

The unchanged parser and corrected test completed the full repository suite:
**3,651 passed, one skipped, and 52 passing subtests in 4702.53 seconds**.
The child finished at 21:05:25.940231 UTC on 2026-12-02; the final result was
sealed at 21:05:26.302820 UTC. Child, supervisor and parent exits were zero,
with no timeout. Source, index, installed-input and canonical preservation
checks matched, including ignored-file membership.

The same candidate also passed whole-tree lint, 16 contract checks and
223 focused tests. Runtime observation recorded 47 module origins and four
schema resources. An offline build compared 38 wheel and 356 source-distribution
members against the guarded source snapshot. Its packaging stderr was retained;
it was not empty. No installation or dependency download was part of that build.

Earlier private controls remain separately attributed: 41 new synthetic cases
and 12 retained XML/taxonomy controls passed, and three positive declaration
cases failed against the frozen predecessor. These checks cover entity refusal,
alternate declarations, duplicate and hidden identifiers, nested scalar fields,
version-promotion refusal and unchanged bytes. Their Python audit traps observed
no open/socket/urllib events within the in-memory controls; this is not a
host-wide network attestation or general XML security claim.

The original harness refusal before tests, its test import-spacing lint issue,
and the initial transplant sandbox refusal remain preserved. The first actual
observer supervisor reported failure after process-inspection permission errors;
its child exit remains unknown. A later scoped absence observation did not
change that result. Repository lint then failed on first-party import grouping.
The one-blank-line correction preserved the test AST and parser bytes. A separate
closed-build-template extra-key finding was corrected before that build attempt;
no build failure is inferred from it. These records are not overwritten by the
later successful checks.

The full suite and build bind the retained source snapshot, including the
previous documentation hashes. This post-result narrative and its execution
record are documentation successors; they were not themselves in that earlier
test or build snapshot. Parser and test hashes remain exactly unchanged.

This records engineering validation, not taxonomy-definition coverage, an
identity bridge, scientific approval or native admission. Original generating
versions, source-wide quotation controls and completed scientific records are
unchanged. The [execution record](../../scripts/adhoc/provenance/ncbi-taxaset-declaration-20261202/executions.json)
maps exact retained private producers, findings and results by hash. Those
mappings do not publish private helper source or close all issue228 obligations.
