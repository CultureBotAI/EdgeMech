# Scientific lifecycle binding findings

Owned preparation for issues #220 and #228. These findings concern the prospective binding reader, not completed scientific results. No live registration, proof admission or SAVE has used this reader.

## V4-BINDING-POST-IDENTITY-001

Filed before correction on 2026-12-01 following independent source review. The reader initially checked the registered Git head and origin only before v4 validation. A concurrent identity change during replay could leave all file hashes intact and escape its final checks.

Disposition: corrected by repeating the same validation-only authorization after replay, without performing a second v4 validation. The first focused run passed 60 tests in 12.45 seconds, including real v4 replay followed by a changed Git head or origin. A fresh process running the preserved pre-fix source produced two expected `DID NOT RAISE` failures and one valid control in 2.28 seconds. Complete validation was pending at that focused checkpoint; later results are recorded below.

The first reviewed source was unexecuted. The later pre-correction source includes separately planned namespace and context-provenance constraints and was preserved before the fix. It subsequently ran only in the offline negative control. These source versions must not be conflated or represented as live application.

| Retained evidence | SHA256 |
| --- | --- |
| Pre-fix reader actually used by the negative control | `f7587f77fd8308e3efc274b1b856255babb9c1e01f65310157e2828a8281d623` |
| Corrected reader used by the first focused run | `16b8ad65bbb45db6e487aa6fe38746144e8619e2d8ed80674fe9c897ee16a87f` |
| Tests used by both runs | `080c7f43bdfa6ca3abce658709ecaeb36858cf84d37a592eed63b8cc99482a87` |
| Focused command receipt, actual exit 0 | `9335bdd84636ceb7b89df2ddb63e38dc9521b60878ef81239aee02496d49c674` |
| Negative command receipt, expected exit 1 | `edbea2a37110f6f4d3a755aac740ca2df25ccf5dde8fdbf08d96bc6b3d215f1f` |

## V4-BINDING-NESTED-SOURCE-002

Filed before correction on 2026-12-01 after independent source review of reader `16b8ad65`. Its complete source closure and top-level proof mapping did not require nested category endpoint/prefix inputs or role bridge/policy inputs to belong to the pre-authorship primary set. A namespace-confined late artifact could therefore supply these interpretation sources despite matching all late hashes. The first 60-test pass did not exercise this distinction.

Disposition: corrected. Before replay, original packet inputs and every top-level proof input, category prefix context/maps/optional endpoint source, and role bridge/policy must match the frozen primary set. Genuinely authored binding/use/qualification/definition records remain eligible only through the separately reviewed late binding.

The corrected focused run passed 66 tests in 13.04 seconds. A fresh process using the preserved pre-fix reader produced five expected `DID NOT RAISE` failures and one valid control in 3.51 seconds. Each negative moved identical retained source bytes into the later artifact set while preserving scientific statements and judgments. They cover category prefix context, prefix map and endpoint source, plus role bridge and policy. Source/test lint passed. All original bytes and earlier results remain preserved; complete validation was pending at that focused checkpoint.

| Retained evidence | SHA256 |
| --- | --- |
| Corrected reader used by the second focused run | `40f748367e32bd0037c07c89656c782b93c7fd5748dc1fbfd3c4b1493eceaf93` |
| Tests used by that run and the nested-source contrast | `35d0503e8edb08ec09156f5dd3c4e3ee1a391f238d8f47980b3631a98b7caca7` |
| Focused command receipt, actual exit 0 | `0748c099327b0ac542b2ff833e2e51b20dd4a70e960fc644379900dcb3a1523f` |
| Nested-source negative receipt, expected exit 1 | `701d7c1aa4e1dc15ec73866eca9031973e96dd7a4ea222cc26f5f8d310ca082c` |
| Focused lint receipt, actual exit 0 | `17b5d267464409b7ada0404442863f7b97f3822486500c2d05f6b27b3b1c4fe9` |

## Final engineering validation

On 2026-12-01 the unchanged helper and tests passed the complete 3,408-test suite
in 538.71 seconds on the frozen 687-file snapshot. The sixteen-file contract
check, lint, offline build and archive readback also passed. The fourteen
canonical files and existing 343-file shared installation remained unchanged.
Independent final readback confirmed this exact scope. Exact results and retained private-source
hashes are mapped in the [validation record](../../scripts/adhoc/provenance/scientific-review-binding-20261201/validation.json).

The two negative runs remain expected exit-1 evidence, not live failures or
passing commands. This reporting update followed the tests; both plan documents
are absent from the archives. No scientific approval, native admission, canonical
SAVE, reviewer dispatch or calibration/production credit is asserted.
