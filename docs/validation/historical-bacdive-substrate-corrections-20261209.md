# Two September substrate decisions and their release occurrences

The September 29 reviews of two BacDive enzyme/substrate assignments identify one eligible frozen release occurrence each. They add two to the 485 previously established individual decisions, giving a lower bound of **487 among 16,044,752 eligible occurrences** before November 20, 2026 at 05:26:45 UTC. Neither appeared in the four historical inventories or the ten individually assessed October taxonomy occurrences. The original source rows, complete finalized producer assertions, original release rows, occurrence IDs and eligibility bits were checked separately. [Glucoside adjudication](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1249) · [Galactoside adjudication](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1250) · [October taxonomy audit](https://github.com/CultureBotAI/EdgeMech/pull/418)

| Release ordinal | Finalized producer ordinal | Physical original mapping lines | Historical occurrences |
| ---: | ---: | --- | ---: |
| 7,526 | 220 | 119 | 1 |
| 7,532 | 222 | 28, 120, 271 | 1 |

The first pair's dated reconciliation includes its exact original mapping record. The final acceptance independently confirmed both corrected assertions in an archive whose SHA-256 equals that of the frozen release. That check also preserved 14 other assertions. Evidence of an individual decision is required before including any of those 14. Current scientific, calibration and production credit for this historical accounting are all zero. The separate private scientific assessment of 7,526 postdates the cutoff. [September 30 reconciliation](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/286#issuecomment-5904201640) · [Archive acceptance](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/1265#issuecomment-5904171308)

## Reproduce the historical minimum

Use the repository Python environment. Supply the frozen KG checkout, September correction archive root and the scope/history evidence root. Retain the original directory layout inside each root. Choose a separate, existing private output directory. These commands use only local historical and accounting inputs.

```sh
reader=scripts/adhoc/trace_bacdive_corrected_enzyme_substrates_20261209.py
overlay=scripts/adhoc/summarize_bacdive_corrected_enzyme_history_20261209.py
python "$reader" 7526 "$OUT/glucoside.json" --kg "$KG" --archive "$ARCHIVE" --evidence "$EVIDENCE"
```

Reopen the control and verify SHA-256 `6c089fd2d96bc47ca5b71bd90d1b73169679c47b75fbe4f445fec8e67740534a`. Its source roles contain only history, scope and original graph evidence. Then read the second correction and assemble the two-case overlay.

```sh
python "$reader" 7532 "$OUT/galactoside.json" --kg "$KG" --archive "$ARCHIVE" --evidence "$EVIDENCE"
python "$overlay" --generation historical --glucoside "$OUT/glucoside.json" --galactoside "$OUT/galactoside.json" --output "$OUT/history-only.json"
```

The second case has SHA-256 `9b7bef9e9f97eddb39933458c66ae997ab1631a348fef20b54235be506f6f3d6`. The historical overlay has SHA-256 `dc2f299477cc46180d6c845db3c59365d92ff669f9c798b72d91f57b68781ed5`.

## Optional later scientific replay

For the separately authored December assessment of 7,526, add `--scientific "$SCIENCE"` to the first reader command and select a new output path. Supply the directory holding the original private assessment, bibliographic inputs and frozen model. The reader verifies the packet's identity, then retains its six authored labels. The resulting case has SHA-256 `3cdc3ea717df9417716003ca4d1efde747178960738352593b1d3ea58a1cc388`. Using that case with `--generation portable` gives SHA-256 `8d2e09efd0d25bf6079a824f96c91454b15df9674774b1b711aa6082f149f103`.

To reproduce the original #409 overlay, use its two original case files with `--generation original`. Its SHA-256 is `9a9b61b007188adae69090f21358173e530eb5ee86beda7ea9e9956c0873737b`. All three overlays contain the same two release identities, producer rows, decision links, counts and credit boundaries. [Coverage skill PR](https://github.com/CultureBotAI/EdgeMech/pull/409)
