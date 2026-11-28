# Source-plan ordering validation

Issues #251/#220/#228, 2026-11-28. A fresh read-only native preflight over unchanged
retained inputs exchanged two runtime rows in its files array. The exact semantic
comparison, excluding only the measured planning timestamp, refused the change
before any configuration mutation. Issue #251 was filed before repair. Original
runtime, inputs, both plans and the failed comparison remain privately preserved.

The isolated successor uses actual base
`b6c30412c6709fd640b09708ffd785e4d5d9951c`. Its sole production change sorts the
runtime set before dictionary insertion, leaving historical member/case/ID order,
aliases, pin validation and exact plan equality intact.

| Frozen code | SHA256 |
| --- | --- |
| Compiler | 1abfc86ce56934ad2d57fdb224645d06bf9ef284ee79dd0f4b7a7e221ac4fb79 |
| Tests | e9fe0bea7722b3305d01b0876991b4c296ed3c528f0233c808a94d73e0ddbc6f |
| Preserved pre-fix compiler | 7e4f30e9a1e3edff89307d654550fab285819d37ce043d76dff90d0639100b34 |

The regression runs the complete read-only native compiler in five fresh Python
processes with distinct hash seeds over the same synthetic retained fixture.
Documented synthetic Git, baseline and source-layout bindings do not bypass native
pin/case validation. Every child must return valid JSON before comparing every
field except the observed planning timestamp; array order is not normalized.
The original compiler fails at the intended equality assertion. The fixed compiler
passes while preserving ten cases, the alias identity, metadata and absent outputs.

| Validation | Retained outcome |
| --- | --- |
| Coordinator pre-fix regression | Intended failure,1failed in9.10s, exit1 |
| Coordinator affected tests | 91passed in26.87s, exit0; before import-order-only correction |
| Independent final affected tests | 91passed in24.22s, exit0 |
| Independent pre-fix regression | Intended failure,1failed in9.49s, exit1 |
| Complete final suite | 2,054passed in396.58s, exit0; empty stderr |
| Maintained lint and contracts | PASS;16contracts at CLAW4fad8df5 |
| Offline build and actual-base append-only check | Wheel/sdist PASS; all seven pairs preserved |

The complete-suite receipt is
`9daa00d594fbd7b7ebfbd5e12d96c65baffe61d5ca7b65eaca4f510b7f0f46dd`;
stdout is `71ac9c50c12b3a3c49e3189d4f5e85ca6fd5d9d6978658f44741cc139abdb6be`.
Independent source/privacy/preservation report is
`5589018a3285d9291dec0ce539a85fc1a232660cd5f59301cc6f1e2e58ccbdf5`.
Its earlier full-suite-pending observation remains historical; the later terminal
receipt supplies the result above. The original lint import-order failure and
before-format snapshot remain retained. Existing deprecation/build warnings are
not suppressed or converted into new executions.

A bounded downstream inspection found no corresponding list-order defect in
the unchanged freeze wrapper: temporary input rows become an expected-input
mapping, equality compares mappings, and persisted JSON sorts object keys.
Manifest file order comes from the compiled files and fixed-role tuple. This is
static reasoning, not an actual freeze or a new cross-process wrapper test.

The old executing target remains unchanged. The source candidate preserves every
canonical blob in its actual base; private original worker artifacts and55 frozen
evidence pins were independently rechecked. Final publication review/readback and
an exact successor runtime/input transition remain separate. No actual compiler
write, source freeze, package launch, canonical SAVE/CHECK, scoring, provider,
census replay or diagnostic was performed by this increment.

Production remains0, A/B and cutoff unset, all694 candidates retained. Original
thresholds,20initialpairs,10separatefinaldrafts, first32's single accepted save and
frozen unsaved occurrence packets remain. Boundary4 branch choice and acceptance
of the historical verifier return stay resolved; outerFAILED1/childUNKNOWN and
unestablished current baseline/readiness remain distinct. No merge or release.
