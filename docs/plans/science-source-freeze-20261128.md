# Enforce compiled input pins around native source freeze

Issues #220 and #228; prospective implementation dated 2026-11-28. The compiler
in draft PR248 preserves the historical engineering manifest and creates a new
configuration. Native freeze recomputes declared hashes. This wrapper enforces
the reviewed compiler receipt and exact expected bytes before and after that
operation, then compares every native manifest row, case and scope field.

The separate source branch uses actual base
`72a21ad62e64cc04845601b80d6023f6a4478c77`. Preserve all canonical pairs in that
comparison base. Historical branches, receipts and unsuccessful attempts remain
untouched. Boundary4 branch choice is resolved for this method; exact candidate,
privacy, append-only and remote-head review are still required.

Read-only planning requires the exact completed compiler receipt SHA, original
specification/manifest/routing/index lineage, all staged input hashes, unchanged
committed runtime and executing source binding. The output is the single private
`source-freeze` sibling of that compiler output. Exclusive directory reservation
allows only one writer. The native manifest is flushed, read back and compared;
native ten-case packet replay and all input/runtime checks must finish before a
completion receipt is published. Partial manifests and even a complete marker
after late failure are preserved for inspection, never overwritten or retried.

This uses the maintained native freeze/verify and original protocol/cohort; it
does not replace validators or weaken thresholds. Wrapper reads use maintained
nonblocking regular-file handles. Native validation retains its own readers.
Like the existing source-binding guard, this assumes a trusted cooperating
workspace; it does not attest a hostile interpreter or prevent every transient
filesystem swap during native code. Final pre/post comparisons prevent acceptance
of observed pin drift; they are not a general OS isolation guarantee.

Test on synthetic ten-case packets first, including the native unguarded rehash
distinction, mutated compiler lineage/runtime, missing or altered manifest rows,
post-freeze and post-replay drift, nonregular inputs, two competing writers and
durability/partial failure. Run focused tests during iteration and the complete
suite, lint, contracts, offline build and append-only check on the final candidate.
Independent review precedes source publication and any separately reviewed real
input co-location/configuration/freeze. No live source freeze is part of this
implementation increment.

Implementation validation is complete for the frozen helper/test bytes:
39focused tests,2,036complete tests and39independent focused tests passed, along
with maintained lint,16contracts,offline builds and preservation of the seven
actual-base canonical pairs. Independent source/privacy/preservation review
reported no blocker. See the [validation record](../validation/science-source-freeze-20261128.md).
Final narrative/publication and exact public-head review remain separate from
that source result and from any real input freeze/readiness disposition.

The historical completed census verifier-return is accepted; its outer exit1
and unknown child exit remain. Current baseline identity and all scientific
gates are unestablished. Production stays zero, all 694 remain, A/B is unset,
and the twenty initial pairs and ten final drafts remain distinct. No provider,
reviewer launch, canonical SAVE, scoring, merge or release is authorized here.
