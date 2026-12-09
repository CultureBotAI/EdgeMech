# Two September substrate decisions and their release occurrences

The September 29 reviews of two BacDive enzyme/substrate assignments identify one eligible frozen release occurrence each. They add two to the 485 previously established individual decisions, giving a lower bound of **487 among 16,044,752 eligible occurrences** before November 20, 2026 at 05:26:45 UTC. Neither appeared in the four historical inventories or the ten individually assessed October taxonomy occurrences. The original source rows, complete finalized producer assertions, original release rows, occurrence IDs and eligibility bits were checked separately. [Glucoside adjudication](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1249) · [Galactoside adjudication](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1250) · [October taxonomy audit](https://github.com/CultureBotAI/EdgeMech/pull/418)

| Release ordinal | Finalized producer ordinal | Physical original mapping lines | Historical occurrences |
| ---: | ---: | --- | ---: |
| 7,526 | 220 | 119 | 1 |
| 7,532 | 222 | 28, 120, 271 | 1 |

The first pair's dated reconciliation includes its exact original mapping record. The final acceptance independently confirmed both corrected assertions in an archive whose SHA-256 equals that of the frozen release. That check also preserved 14 other assertions. Evidence of an individual decision is required before including any of those 14. Current scientific, calibration and production credit for this historical accounting are all zero. The separate private scientific assessment of 7,526 postdates the cutoff. [September 30 reconciliation](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/286#issuecomment-5904201640) · [Archive acceptance](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1265#issuecomment-5904171308)

## Reproduce the private receipts

Use the repository Python environment. Supply the frozen KG checkout, the September correction archive root, the private history/scope evidence root, and the directory holding the 7,526 bibliographic inputs, frozen model and original authored assessment. Retain the original directory layout inside each root. Choose a separate, existing private output directory. The portable receipts record logical source roles and hashes independent of the user's home path. The six authored labels are read from the original private packet after its hash and occurrence identity are verified.

Run the first command, then reopen the file and verify SHA-256 `3cdc3ea717df9417716003ca4d1efde747178960738352593b1d3ea58a1cc388`. The commands take no network action.

```sh
reader=scripts/adhoc/trace_bacdive_corrected_enzyme_substrates_20261209.py
overlay=scripts/adhoc/summarize_bacdive_corrected_enzyme_history_20261209.py
python "$reader" 7526 "$OUT/glucoside.json" --kg "$KG" --archive "$ARCHIVE" --evidence "$EVIDENCE" --scientific "$SCIENCE"
```

After the control, read the other reviewed correction and assemble the two-case overlay.

```sh
python "$reader" 7532 "$OUT/galactoside.json" --kg "$KG" --archive "$ARCHIVE" --evidence "$EVIDENCE" --scientific "$SCIENCE"
python "$overlay" --generation portable --glucoside "$OUT/glucoside.json" --galactoside "$OUT/galactoside.json" --output "$OUT/history-v2.json"
```

The second case has SHA-256 `9b7bef9e9f97eddb39933458c66ae997ab1631a348fef20b54235be506f6f3d6` and the portable overlay has SHA-256 `8d2e09efd0d25bf6079a824f96c91454b15df9674774b1b711aa6082f149f103`. To reproduce the original #409 overlay from the two original private case files, run the same overlay command with those files and `--generation original`. Its SHA-256 is `9a9b61b007188adae69090f21358173e530eb5ee86beda7ea9e9956c0873737b`. Both overlay versions contain the same two release identities, producer rows, decision links, counts and credit boundaries. [Coverage skill PR](https://github.com/CultureBotAI/EdgeMech/pull/409)
