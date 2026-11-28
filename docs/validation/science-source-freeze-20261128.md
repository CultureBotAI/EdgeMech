# Native source-freeze wrapper validation

The new wrapper closes a concrete expected-pin gap: maintained native freeze
recomputes declared hashes. It now accepts an exact reviewed compiler receipt,
checks all original lineage and current runtime/input pins, reserves one private
attempt, then compares the complete native manifest and replays original packets.
It rechecks inputs and persisted outputs before publishing completion. This is
source-input preparation, not evidence entailment or scientific calibration.

Actual comparison base: `72a21ad62e64cc04845601b80d6023f6a4478c77` (draft PR248).
Frozen helper SHA256 `c4fa6030841774abf25b44753a004463689356a8f2236b95c4e21cc135d0c97e`;
test SHA256 `f7073e83f9462b4bc55dfa1c84ef6955f8cc9302eecbb34e0ace6a538c21b97c`.
Neither changed during validation or independent review.

| Check | Actual result |
| --- | --- |
| New focused tests | 39 passed,14.59s,exit0 |
| Complete suite | 2,036 passed,384.28s,exit0 |
| Independent focused process | 39 passed,11.91s,exit0 |
| Maintained lint | Passed across source,tests and adhoc helpers |
| Pinned CLAW contracts | All16 verified |
| Offline wheel and sdist | Built successfully from retained tracked-source snapshot |
| Actual-base canonical validation | Seven valid pairs; all14basefiles unchanged |
| Independent source/privacy/preservation | PASS for exact initial four-file candidate |

The complete process ran2026-11-28T17:05:06.593403Z–17:11:31.615603Z;
receipt SHA256 `ad06687cae59c2caa538341eea09cdead13853bc15195027f4fef7ee8c645d3a`,
stdout SHA256 `b89ba1bbec47fb4c1883124007ec3d24280f22da36e237830d045bf07b364003`,
stderr empty. All test fixtures,TMPDIR and caches were in owned durable storage
outside the tested repository. Independent receipt
`4787d990c04e608ff903106abc666dc2cfc3041e40658baf8f8fcff57d5b9bb4`
binds its separate process. Review report
`42f0f1afefecfc7e3f943e1b6cba0b18ff6da1f4ecc02ac78c4ade2882c92bbc`
predates the complete-suite terminal observation and accurately retained its
then-pending status. This validation record supplies that later terminal fact;
it does not rewrite the independent report or infer its final publication review.

The meaningful control runs unwrapped native freeze after changing a synthetic
authority: native freeze and verify accept the recomputed hash, while the wrapper
refuses it. Other tests cover stale original/spec/index/runtime pins, duplicate
keys, nonregular members, altered/missing/extra manifest rows, case/evidence alias
changes, drift around freeze/replay, owner changes before mutation, exclusive
competing writers and late failure preservation. Positive tests retain all ten
synthetic original cases and distinct same-byte evidence IDs. They use real native
freeze/replay with synthetic Git/cohort observations, never retained live sources.

The first focused invocation exited3 before collection because pytest rejected
its relative cache path. Receipt
`026a0292d31ce3e30075ee6cc214779652814044121f0e36e894212594d830ea`
and stderr remain private. The absolute-path successor passed with unchanged
source/test bytes. This was an invocation failure, not a demonstrated source bug.

Wrapper reads use maintained bounded regular-file handles; native readers remain
unchanged. Guarantees cover a trusted cooperating workspace, not hostile OS or
interpreter isolation or every transient swap. A failed late publication may
leave a complete marker alongside failure evidence. Preserve and inspect it;
never retry, overwrite or infer success just from its presence.

Public files expose source,tests and sanitized hashes/results only. Original
operational receipts and retained bodies remain private and unchanged; no Git
history sanitization is claimed. Final narrative/publication and exact-head
independent review remain separate. No real source freeze, provider call,
reviewer launch, canonical SAVE, scoring, merge or release occurred. Production0,
all694,A/Bunset, original thresholds,twenty initial pairs,ten separate final drafts,
accepted first32 once and frozen unsaved occurrence evidence remain unchanged.
