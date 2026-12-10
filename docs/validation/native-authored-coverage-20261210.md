# Native M5 cases outside the 63-original versioned ledger

The December 9 records establish **74 distinct eligible September originals with six authored assessments**. The versioned ledger contains 63. The native files supply six further originals with explicit category labels and five with narrative findings on each of the six axes. The eleven are disjoint from the 488 dated historical originals and the frozen ten. One of the 63 already has dated historical evidence, giving **561 distinct originals** across dated history and observed current six-axis work. The corresponding count for the versioned ledger and dated history is **550**. The comparison adds zero calibration, formal scientific or production admissions. [Versioned ledger](https://github.com/CultureBotAI/EdgeMech/pull/530) · [Historical minimum](https://github.com/CultureBotAI/EdgeMech/pull/425)

| Native evidence among 22 bounded originals | Original count | Already in the 63 | Outside the 63 |
| --- | ---: | ---: | ---: |
| Named category on each of six axes | 7 | 1 | 6 |
| Authored finding on each of six axes, no category field | 5 | 0 | 5 |
| Source or model preparation | 9 | 4 | 5 |
| All six axes recorded as unperformed | 1 | 0 | 1 |

The six additional originals with categories are 7,600, 3,076,496, 3,076,998, 3,077,186, 3,077,222 and 7,773,545. The five with narratives are 7,529, 7,536, 7,594, 7,599 and 3,077,260. The duplicate six-axis original is 3,225,222. Earlier native source or model preparation concerned four originals that have six-axis entries from other work in the 63: 3,065,840, 3,341,761, 3,442,723 and 3,474,350.

The bounded roster comes from the M5 worker inventory through Task210 and the Task211, 212 and 214 addenda. For 7,594, Task210 supplied a six-axis narrative. Checkpoint 319 independently verified the case digest, paper-abstract and source/model readbacks. For 7,773,545, the original native save failed for lack of space. The same worker later persisted the six labels and attribution. Checkpoint 330 independently verified the recovered case and persistence readback. These checkpoints document their stated verification scopes. Each additional original remains outside the separately versioned ledger. A coordinator's verification of source bytes does not establish an independent verdict on all six axes.

### Reproduction

The native projector reads only the listed, byte-authenticated existing cases or neutral locators, worker receipts and named operator checkpoints. Its output gives each case's original identity, source and readback digests, authored axis pointer, and verbatim category strings where present. The reconciliation reopens the September census shards and scope bitmap, recomputes each original identity from its row bytes, and checks the identities against the 43-case census, two-case increment, eighteen later sparse entries, four historical authorities and calibration roster. Private evidence remains in the existing stores.

With `OUT` set to an existing private M1 directory and `B` to the M1 evidence root, first run the following commands for `phase=canary`. Read back the receipt and compare its digest before running `phase=full`. Set `M5` to the approved SSH host alias and `SCIENCE` and `OPERATOR` to the M5 science checkout's `.temp` directory and the source-ordering checkout's `scripts/adhoc/.temp` respectively. `CENSUS` names the maintained full native overlap census. Use the repository Python environment for the reconciliation.

```bash
umask 077
set -C
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes "$M5" \
  /usr/bin/python3 -I -B - --science "$SCIENCE" --operator "$OPERATOR" --phase "$phase" \
  < scripts/adhoc/project_native_authored_coverage_20261210.py > "$OUT/native-$phase.json"
python scripts/adhoc/reconcile_native_authored_coverage_20261210.py \
  --phase "$phase" --projection "$OUT/native-$phase.json" --root "$B" \
  --census "$CENSUS" --out "$OUT/reconcile-$phase.json"
shasum -a 256 "$OUT/native-$phase.json" "$OUT/reconcile-$phase.json"
jq '.summary' "$OUT/reconcile-$phase.json"
```

The original ordinal can be looked up directly in the saved metadata:

```bash
jq '.rows[] | select(.ordinal == 7594)' "$OUT/reconcile-full.json"
```

| SHA-256 | Canary, original 7,594 | Full, 22 originals |
| --- | --- | --- |
| Native source projection | `549172e091868f32493e8edeb6691623e5d6c360d93d0b1b1203e8542a01af45` | `19b17aeca0566110a92a7edf5fd2d5af3a58c0fa94686c6a6a67a9335e659351` |
| Reconciliation | `0fa37e7dd66e6c213f4ebb32875855f510ffaed9946933e2af4b1ad766727af1` | `229c229e06a996094c13ebbb196dc2d7b852fb47613ee6aefd3306dfaeb21343` |

The complete canary row also appears unchanged in the full comparison.
