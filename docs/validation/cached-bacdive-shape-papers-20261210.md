# Cached papers for the September BacDive cell-shape inventory

The December 10 05:36 UTC M5 inventory contained verified PDF or full-text objects for 21 DOI keys within the 84,671-key BacDive reference and bibliography roster. A shape field directly cited a cached paper on 16 of the 15,576 eligible September occurrences. These 16 occurrences cover 15 BacDive records and 14 distinct papers. The observation-level join preserves raw reference owners, the producer row, the release occurrence ID and the cached object and record checksums. A paper lead still requires passage-level review.

The compiler check includes the 3,702 compilation-linked occurrences and the accepted original-paper routes in [#367](https://github.com/CultureBotAI/EdgeMech/pull/367), [#369](https://github.com/CultureBotAI/EdgeMech/pull/369) and [#499](https://github.com/CultureBotAI/EdgeMech/pull/499). Within the measured body inventory, zero cases qualified through a strain-and-shape match to an original-paper DOI in the compilation. One additional case had a cached candidate and an unresolved strain match under the dataset rule. Its private entry retains that disposition. An unresolved descriptor, a cross-reference alone or the compilation's own DOI cannot establish a strain-matched primary article. Cached-body availability outside the measured DOI roster remains unknown.

Nine of the 16 direct-field leads were absent from the dated 112 authored, 488 historical and ten identity-only sets. The operator checks current reservations and completions before offering a case. Scientific, calibration and production increments were each zero.

| Private receipt | SHA-256 |
| --- | --- |
| One original and its cached publication | `94eb2783f1e87c143f229c1bc1580096c94f38092ac96518bb82ec552a7bc5f6` |
| All shape occurrences | `5aa53d1c6960b5c6b9f61aecdc842ad5f14a1e62998ee28fc60dae2bbc963b1c` |
| One original with its dated review history | `423d5e2fe55dae1cf36fb20017ebda64a32043a359871f1a0d9e56ee2db06bc3` |
| Full history screen and source strain names | `e8343d16d1f26b762234fbcf6c25b8a9b91c11b4760922c5b29aaa13fccb31d0` |

Supply the private source root, frozen raw BacDive file and the original canary ordinal from the operator handoff. Create a fresh private output directory. The two full commands authenticate the actual canary bytes before reading their cohort inputs.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
suite=scripts/adhoc
"$PYTHON" "$suite/cached_bacdive_shape_queue_20261210.py" --root "$B" --ordinal "$PILOT" --out "$OUT/pilot.json"
"$PYTHON" "$suite/cached_bacdive_shape_queue_20261210.py" --root "$B" --verified-canary "$OUT/pilot.json" --out "$OUT/full.json"
"$PYTHON" "$suite/screen_cached_shape_history_20261210.py" --root "$B" --raw "$RAW" --queue "$OUT/pilot.json" --out "$OUT/hist-pilot.json"
"$PYTHON" "$suite/screen_cached_shape_history_20261210.py" --root "$B" --raw "$RAW" --queue "$OUT/full.json" --verified-screen-canary "$OUT/hist-pilot.json" --out "$OUT/hist-full.json"
```
