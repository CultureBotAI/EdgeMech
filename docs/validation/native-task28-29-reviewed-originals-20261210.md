# Task 28 and Task 29 nonblind originals

Five individually saved and independently checked originals extend Task 25 to **100 versioned six-axis originals and 112 with observed authored review**. The unions with 488 dated historical originals reach **587 and 599**. All five additions are eligible and outside the historical 488 and frozen calibration ten. The first two increments remain reproducible at 96/108 and 97/109. Formal scientific, production and calibration credits are zero. [Previous five-case readback](https://github.com/CultureBotAI/EdgeMech/pull/586)

For the first two originals, one assessor directly inspected all four pages of a retained publication. The other recorded another reader’s account of a publication and opened zero pages. The second independent final also records a command that displayed administrative repository filenames. It found no evidence that the assessor read another case’s contents. Both independent reviews checked the six saved decisions. The outer exits are subsequent observations with their own receipts.

Of the remaining three, one assessor inspected an eight-page publication. The reviewer accepted the saved artifact and retained a process-provenance hold because a child ran an unpreserved verifier. The final two assessors had zero personal article-page access. Their reviewer verified each original’s native terminal, scoped startup record, six saved categories, complete artifact inventory and separately observed caller exit. Both reviews preserve the limits of the input-access history and the reader’s corrected directory check. All five companion originals remain comparison only.

## Reproduction

Use the same private evidence root and September release directory as in the [Task 25 replay](native-task25-reviewed-originals-20261210.md). Each invocation checks the manifest chain, registered sources, physical release row, native output, independent final and caller exit.

```sh
set -eu
run_append() {
  python scripts/adhoc/append_nonblind_assessments_20261209.py \
    --root "$EVIDENCE" --release "$RELEASE" \
    --manifest "docs/reviews/nonblind-census-manifests-20261209/$1.json" \
    --manifest-sha256 "$2" --previous-sha256 "$3" --out "$OUT/$4.json"
}
run_append 34-task28-canary 09769df1ce0c0c39fdf2324b30b77f7855ec62fadde308043c79f1a3b0170539 \
  b7b735bfd0cad9c3ca8160595aedfc7cbcc23c1c0490173e4c6b2d9e90a1d5e3 canary
printf '%s  %s\n' d09948d774daf7388ba30f968442613a8e803af1611e532c98d4a16b68578e5c "$OUT/canary.json" | shasum -a 256 -c -
run_append 35-task29 a02fc6c21b13478c6efa92c9a41d1c01eef4cb16cc537345239aa53538faa55e \
  09769df1ce0c0c39fdf2324b30b77f7855ec62fadde308043c79f1a3b0170539 two-reopened
printf '%s  %s\n' 5692691ea42f8ce690612a04e5f27cb9c7a48cc6970ce4dc41b1b8067cb36241 "$OUT/two-reopened.json" | shasum -a 256 -c -
run_append 36-structured-one-canary e7be2b5861b0b49072d02589babd2c5f662e8d0ce587334cd0ae264556a04867 \
  a02fc6c21b13478c6efa92c9a41d1c01eef4cb16cc537345239aa53538faa55e structured-only
printf '%s  %s\n' 84469d33bb2a94760bb88c13a13b9dba1edd18422f2e965a5317896070debb9f "$OUT/structured-only.json" | shasum -a 256 -c -
run_append 36-task29-remaining 395d154bddec06ea1e8f1112b2a26f4730da784e4df7792b54df49e7d6e8f74d \
  a02fc6c21b13478c6efa92c9a41d1c01eef4cb16cc537345239aa53538faa55e full
printf '%s  %s\n' 2f7cff68530e9dd31e157bb97062423ad2d37fb00cecc0db65c5fbe1bd0cc28b "$OUT/full.json" | shasum -a 256 -c -
```

The one-original structured-review canary and the three-original successor both start from the same two-case result. The full run contains the identical canary row once. All 50 sparse rows from Task 25 remain identical.
