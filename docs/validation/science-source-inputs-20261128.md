# Source-input compiler validation

The new compiler produces a private, reviewable native-freeze configuration while
preserving the immutable historical manifest and all original cases, packet/source
bindings and evidence IDs. Every historical member has an explicit disposition;
current runtime pins are distinct from historical code. Identical hashes do not
collapse evidence aliases. Old reviewer-view fields are mapped explicitly and
deferred to the existing initial builder. Every member of the supplied retained
staging index is checked; this is not a fresh filesystem census.

The exact helper7e4f30e9 and test30d3d4df passed34focused tests in4.53s and
1,997complete tests in369.34s, both exit0. The complete run finished
2026-11-28T16:29:06.764984Z with empty stderr. Independent source, privacy and
preservation review found no blocking defect and separately passed34focused
tests in5.23s. Lint, all16pinned contracts, offline wheel/source builds and native
append-only/readback of all seven canonical pairs in the actual comparison base
also passed. Source/test bytes stayed fixed throughout final validation. Fixtures,
TMPDIR and caches stayed in durable owned staging outside the tested repository.

Tests exercise native synthetic ten-case replay, immutable historical bytes,
unchanged case/evidence bindings and aliases, explicit old/current runtime
mapping, missing/stale staging members, unused-index member drift, old instruction
and runtime substitution, missing cases, duplicate JSON keys, symlinks/FIFOs,
foreign executing source, import-byte/inventory drift, dirty runtime, existing
outputs, partial write failure, post-write drift and competing writers. Only the
synthetic positive test calls native freeze/verify; the compiler never does.

Earlier attempts remain preserved. Focused01 retained one failed expected-message
assertion and28passes: the invalid packet pin was correctly rejected by an earlier
staging/historical-pin check. Focused02 retained a collection error caused by test
import ordering. The first lint run retained that import-order finding. Triages
preceded corrections; production source did not change. Neither setup failure is
misrepresented as a meaningful pre-fix production regression.

Exact source, command-result, independent-review and build hashes are in
[the public provenance](../../scripts/adhoc/provenance/science-source-inputs-20261128/implementation.json).
The independent initial review covers the frozen four-file source candidate;
the later validation narrative requires its own delta readback before publication.
The actual comparison base is2479b9bc85058c4f8552140c02bd15203eadff25 from draft
PR247. Original worker evidence and all seven base canonical pairs remain intact.
No historical Git sanitization or scientific self-review is claimed.

Actual retained-input compilation, content/navigation review and native source
freeze remain separate. A future freeze must enforce the compiled expected pins
before and after invocation, because native freeze itself computes current hashes.
No real configuration, scientific package, reviewer, provider request, SAVE or
scoring run occurred in this increment. Production0, all694, A/B/cutoff limits,
original thresholds,20initialpairs and10separatefinaldrafts remain unchanged.
Boundary4 branch choice and historical census verifier-return acceptance are
resolved scoped decisions; outerFAILED1/childUNKNOWN and current baseline limits
remain unchanged. Merge/release remains unauthorized.
