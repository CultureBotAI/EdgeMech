# Case-evidence navigation preflight validation

Issue #253 was filed before the repair on a separate owned branch based on
`fa79c6a8c7422998857e80814f621837fc7538d1`. The builder now rejects missing
case-evidence navigation during its read-only plan, before package reservation.
The downstream native contract remains unchanged. Mechanical packet evidence
retains its exception, and unassociated authority may remain coordinator-only.

Exact builder SHA256:
`c5671dd70e55120ffdf6b3334e9583dd995a29460290353742a2fab8dbb89f27`.
Exact test SHA256:
`45b1d3bc25d283d60575d4cb2593bcca485eaede3df0cd4b2aa1e17226b3a8b3`.

Four fresh-process tests failed meaningfully against the original builder
`79b0e1de6a120378484ec4b1e0487ae43e919d1d857039c7c6cd3f9bbe0c5843`:
two read-only plans failed to refuse omitted case-linked authority/paper inputs;
two write attempts reached the downstream refusal after creating package output.
All four synthetic attempts and the exact pre-fix source snapshot remain private.
No live package was mutated to demonstrate the defect.

| Check | Actual result | Private receipt SHA256 |
| --- | --- | --- |
| Pre-fix regressions |4expected failures,1.68s,exit1|ee3dca34d628c79fcbbb051c598dfc77e5fa973773f89f05787c8faba1c626f5|
| Repaired focused suite |31passed,3.73s,exit0|e27697df4e5a7edc22ccc7dd42f8095a9ac41ae9f9c5fc71590934c2c18324bf|
| Maintained lint |PASS,exit0|c6b649bcba1914df555da2c64e43b3ee1b6312bdd14cb17934e203649d9ad9b0|
| Pinned contracts |16verified,exit0|7886ba4d86110d62434ea1d838b1908c6f2c4319d028589640ede7c9298e998e|
| Complete suite |2,059passed,394.75s,exit0|1a33cbe74cb953475bcee945517f880f469995f8475026bf51c82900d3f8799a|
| Independent focused suite |31passed,4.44s,exit0|efde755a3bc3b781accbcce44968a25919455bf93956cb108b1955ff07294562|
| Independent pre-fix negatives |4expected failures,1.68s,exit1|bee6fa92c813cfc02d8d2eb3919c5267a17db0b2a28ff4ef85a07a74beebc6c3|
| Canonical append-only/readback |7valid pairs against actual base,exit0|043c0ae65c9bf76dd020a25bb946959eafb0227c80bc1c9a6ff6c24778877e24|
| Offline wheel/sdist |Both built,exit0|80c9f15987e0144bb6e96a4395c8d42f4dec1d314f65027c1ea44d66dc116b99|

The complete suite ran19:33:56.955028–19:40:32.422970Z with empty stderr;
stdout SHA953bc237976591a06ab7b2bee34e5529c0fdde5794b9d25f9f22bc82bfddfdd4.
Independent source/test/plan review found no blocking defect, checked all14
actual-base canonical files and verified the retained pre-fix snapshot's582pins.
The independent report digest is035badddef2858beb4932a38a9cdd23088b5526894b217ef0ec72284b68bb18c;
completionf44788871867e82d5a9451128a3a7f6c58b0980509f740fe32d453f95b7d445b.
Offline build snapshot4af3968eb7edf8a0463945ff16d0906c5a7a4018cd021c75bab741a0b6bb353d
retains the same final code/test pins. It produced wheel
7e832a09e4458ae53685fa8871fd240283fd673520ab94d7bc0dbd52cda873b2 and sdist
2b2ec5aef8eb26b490bde3c0e29cb6f6b4fe8cc433aa7ed9469d21407b336a0c.
That snapshot precedes this validation-record update; final publication bytes
and their build are bound separately in the exact candidate review to avoid
self-referential artifact hashes. Source/test bytes remained fixed throughout
the complete and independent focused suites. Engineering validation passes;
publication and exact-head dispositions are recorded separately.
The full-suite pytest fixtures, TMPDIR and pytest cache are durable and outside
the tested checkout. Recorder state and the Ruff lint cache remain durable and
private within the checkout. This cache-location clarification leaves the built
source/test bytes and all retained validation results unchanged.

This is a prospective engineering repair. The earlier accepted source-input
manifest/runtime and its configuration/freeze/replay receipts are unchanged.
The private retained-evidence navigation proposal remains explicitly partial and
requires independent content/exposure review. A content choice incompatible with
case coverage must be resolved through reviewed evidence/lineage preparation,
never hidden ID removal or unauthorized disclosure. No paper-access, scientific,
calibration or production credit follows. All original thresholds, twenty initial
pairs, ten separate final drafts,694candidates and census exit facts remain.
No live package execution, new reviewer, scientific SAVE/scoring, merge or release.
