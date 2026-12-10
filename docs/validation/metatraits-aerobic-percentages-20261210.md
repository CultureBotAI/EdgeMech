# September MetaTraits aerobic-edge percentages

The frozen September release contains **55,496 eligible original occurrences** from `infores:metatraits` with a numeric `NCBITaxon:` subject, predicate `METPO:2000102` and object `METPO:1000602`. They cover **38,201 distinct subject identifiers**. Of these, 16,751 have both a zero and a 100 in the released `has_percentage` column. This includes one subject with an additional intermediate value. No row in the selected cohort has a missing or invalid percentage. These counts measure the serialized graph and carry zero scientific review or production credit. [Full aggregate](metatraits-aerobic-percentages-full-20261210.json)

| Percentage values present for the subject | Distinct subjects | Original occurrences |
| --- | ---: | ---: |
| Zero only | 20,617 | 20,617 |
| 100 only | 241 | 241 |
| Zero and 100 only | 16,750 | 33,500 |
| Intermediate only | 86 | 123 |
| Zero and intermediate | 483 | 966 |
| 100 and intermediate | 23 | 46 |
| Zero, intermediate and 100 | 1 | 3 |
| **Total** | **38,201** | **55,496** |

There are 37,851 zero-valued rows, 17,015 rows at 100 and 630 rows strictly between zero and 100. Those 630 rows represent 593 subjects. Overall, 20,907 subjects have one selected original, 17,293 have two and one has three. Different rows with the same subject each count as one occurrence. The grouping uses exact subject identifiers without inferring taxonomic rank, a biological outcome, an observation donor or an underlying study.

The #335 eligibility census found 4,365,897 eligible and zero excluded `infores:metatraits` originals. The full scan authenticates its header and all 17,637,435 release rows, and matches that producer total. The canary reads the separately verified original rows 180763 and 180764. The full result also reports all selected rows for that same subject and reproduces the canary's two-row profile. [Eligibility census](eligible-citation-routes-full-20261209.json) · [Canary aggregate](metatraits-aerobic-percentages-canary-20261210.json)

## Reproduce

Set `EDGES` to the original September 29 merged edge TSV and `OUT` to an output directory. The two JSON outputs contain aggregate counts and input digests. [Streaming counter](../../scripts/adhoc/count_metatraits_aerobic_percentages_20261210.py)

```sh
(
  set -eu
  run_count() {
    python scripts/adhoc/count_metatraits_aerobic_percentages_20261210.py \
      --edges "$EDGES" --baseline docs/validation/eligible-citation-routes-full-20261209.json "$@"
  }
  run_count --phase canary --output "$OUT/canary.json"
  printf '%s  %s\n' fced5f14ecc08db638bd400f6262814c6f70bb899b035220b97b00096c8ff1eb "$OUT/canary.json" | shasum -a 256 -c -
  run_count --phase full --verified-canary "$OUT/canary.json" --output "$OUT/full.json"
  printf '%s  %s\n' d174b79c246d276d43f45d97af185b7e44dff4671674670babadbd4c0fc283db "$OUT/full.json" | shasum -a 256 -c -
)
```
