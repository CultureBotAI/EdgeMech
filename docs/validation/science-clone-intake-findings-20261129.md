# Science clone intake — independent findings and owner triage

Date: 2026-11-29 UTC. Issues #220, #228 and #206.
Independent Task45 findings digest: `5b469c9d590fb930b5a5e99931ac490276672ed63484a65279d548cbd63f10b3`.
This record is filed before implementation. Frozen science runtime and accepted package remain unchanged.

| Finding | Owner disposition | Required next artifact |
| --- | --- | --- |
| TASK45-PROVISION-EXECUTION-CONTROLS-001 | Accepted; open before provisioning | Separately reviewed provisioner/caller with exact tool/source/owner bindings, durable temporary/cache paths that reach child processes, exclusive complete per-step command streams and statuses, and short context-managed metadata ownership. Installation/probing must run outside that lease. |
| TASK45-EXACT-SCIENCE-INTAKE-002 | Accepted; open before transfer | Parameterized exact-intake helper and offline tests. Recompute the immutable manifest/package union, verify committed members, copy only named absent private inputs, preserve modes required by the manifest, and retain partial failures without retry. |
| TASK45-RETAINED-PREFLIGHT-CLOSURE-003 | Accepted scoped future-readiness limitation | Separately reviewed minimal supplemental preflight bindings only when a checker requires them. Do not restore historical package outputs or refresh old helper pins. This does not reopen accepted package/input navigation. |

The reviewed core dossier covers all340 manifest members and18 package output files with13 overlaps:345 unique paths and20,162,400 bytes. Of these,175 committed files total2,660,390 bytes and170 private inputs total17,502,010 bytes. Three private Fresh47 leaves explicitly require destination0600; the other167 use0400. Source bytes and modes stay untouched. All68 reviewer-facing paths and ten original case/evidence bindings remain exact.

The independent actual-base canonical inventory contains14 files in seven pairs,432,356 bytes. The implementation must enumerate the actual comparison base rather than use that count as a general rule; no canonical review is manually copied or newly authored. Execution inventory168 and installed contracts16 remain distinct bindings, not additions to the future transfer allowlist.

Additional source/preflight references are deliberately outside the345-path core. The historical380-member engineering manifest has97 outside-core paths and historical hash differences; the406-source-freeze inventory has87 outside-core paths. The inspected combined additional-reference set contains106 paths,94 regular files and12 absent historical outputs. It is an availability/disposition table, not permission to copy or recreate those outputs. Historical bootstrap receipts and absolute packet dependencies cannot substitute for actual same-clone readiness.

The next bounded implementation addresses exact intake first, entirely with synthetic offline fixtures on this source branch. Test the positive exact union/count/mode path plus duplicate/conflicting pins, omitted or extra paths, role/visibility/case drift, traversal/symlink/FIFO/nonregular input, existing destination, source drift, failed copying, durable publication failure, canonical preservation and zero scientific mutations. Provisioning controls remain a separate reviewed implementation boundary; no live operation is enabled by passing these tests.

Private evidence: Task45 A digest `1d24dfb4d86a291e5c4de4326857377d6ab9538fd767c9654536c2dd5f890c59`; B digest `b99f888a3badd71c711e8bd9ef5a202179db3d2ab5c637a0e9b4865f99fd3ec9`; exact intake digest `7a5a0ca7d799f0731b595b2490fa44332ad7a6053af856374277ccc8a3ddbaf6`. Operational paths, identities and retained bodies remain private. Current repaired validation is recorded below and in the adjacent validation report; exact publication readback remains separate. No new clone, SAVE/CHECK, scoring, reviewer launch, production credit or merge is authorized here.

## Task46 finding, accepted before repair

Independent review found `TASK46-TARGET-PACKAGE-INVENTORY-001` (medium): helper `862bb485` checks complete source package membership but only named destination leaves. An ignored extra destination file, symlink or FIFO can survive a result labeled `copied_and_read_back`. The independent finding digest is `875af7913dab03fc9f5e1c999a5f5687ba9d0f34e2139927e77d3027b32a10e6`; review digest `61096df4aa9c156f468ff0e3b7a28590fc2c3c262f91377261eee598d4c98633`. Owner triage `f82935bc53ce147b1dbc8b0981f02d8a00136656bac56009c085d224bb4bc10b` precedes the repair.

Require exact destination package topology before copying, repeat the check inside the lease, and require exact membership after copying. Preserve valid empty expected parent directories; refuse unknown bytes and nonregular entries without deleting them. Add destination-side regular-file, symlink, FIFO and extra-directory negatives, lease-time and post-copy contamination cases, and a valid empty-parent control. Demonstrate the new negatives against the preserved original helper in a fresh pytest process before treating the repair as tested.

The blocked candidate's72 independent focused tests and2369 complete tests passed. Those passes do not resolve the missing distinction. Its exact source/test bytes,608-file build snapshot, command streams, publication/privacy and actual-base preservation review remain retained. No real transfer or scientific operation occurred. The accepted scientific package and runtime are outside this repair. Repaired source, focused/final validation and independent delta review remain pending at this triage entry.

## Repaired source disposition

Task47 independently resolved `TASK46-TARGET-PACKAGE-INVENTORY-001` on helper `47377999`; review digest `d591c97634ad351229e572f1fa32d153c6753e8c49b8e613467319c15250850a`. The original HOLD is preserved. All12 newly added negative cases failed meaningfully against the original helper in a fresh process; the positive control passed. The repaired candidate passed85 coordinator and85 independent focused tests, followed by2382 complete tests in481.85s, lint, pinned contracts and offline builds. Actual-base14 canonical files remain unchanged. See [the validation report](science-clone-intake-20261129.md) and the source/result provenance mapping for exact pins.

The exact-intake implementation finding002 is addressed in this source/engineering scope. Real transfer still requires its concrete invocation/data/runtime gates. Provisioning execution controls001 and supplemental readiness closure003 remain separately scoped future work; they do not reopen this repaired source finding or the accepted frozen package. Final publication-delta and exact remote-head review remain required; no live transfer or scientific authorization follows.
