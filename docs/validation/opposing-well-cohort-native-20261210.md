# Two opposing API ZYM wells across 3,206 BacDive records

A replay of the September BacDive producer reproduced all 19,236 eligible physical rows in the frozen [two-well roster](https://github.com/CultureBotAI/EdgeMech/pull/573). The proposed kit and producer corrections preserve both signed wells in all 3,206 records. The alkaline GO assertion with the naphthol well’s sign disappears for every record. The corresponding EC assertion disappears for 2,924 records. A separate source field still emits that EC sign for 282 records. This is a comparison of candidate producer output. The archived release and individual review counts remain unchanged. [Kit correction](https://github.com/CultureBotAI/assay-metadata/pull/25) · [KG producer correction](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2158)

| Alkaline well | Naphthol well | Records | Naphthol-sign EC removed | Naphthol-sign EC also emitted by the enzyme array |
| --- | --- | ---: | ---: | ---: |
| Positive | Negative | 1,382 | 1,238 | 144 |
| Negative | Positive | 1,824 | 1,686 | 138 |
| Total | | 3,206 | 2,924 | 282 |

The directly encoded raw enzyme array was also run through the corrected producer with both strain wells withheld. It produced a single EC sign in 2,924 records and both EC signs in 282. This identifies an additional computational source for those 282 retained assertions. It gives no independent evidence of enzyme activity. The comparison covers the two named API ZYM fields, raw enzyme entries with explicit EC 3.1.3.1, their reference owners and the complete supplied kit metadata. No other well in these served files maps to EC 3.1.3.1 or GO:0004035. The 783 list-valued panels audited in [the separate exposure report](https://github.com/CultureBotAI/EdgeMech/pull/569) fall outside this roster.

### H-12 opposite-direction control

September original 4,407,354 assigns negative alkaline phosphatase activity to BacDive 140730. Its positive counterpart is 4,407,353. Raw panel reference 43509 identifies Wang et al. (2017), PMID 28866998. Table 1 on printed p. 3463 qualifies the alkaline observation as weak, and the species description on p. 3465 records the weakly positive alkaline and negative naphthol results. The native enzyme array also contains an alkaline EC entry with the literal activity `+/-` under that primary reference and a `+` entry under automatic reference 68382. The enzyme-array-only output has one positive alkaline EC row. The candidate keeps the reported negative naphthol well, removes the negative EC and GO rows, and retains the positive alkaline well and molecular rows. Each retained strain edge carries the BacDive record URL. Its field-linked paper DOI and same-item PMID remain distinct from the producer's publication column. The [earlier 6810 control](oenococcus-opposing-wells-native-20261210.md) has the opposite pair of well signs. [Primary paper](https://doi.org/10.1099/ijsem.0.002140)

### Physical changes and scope

| Native run | Node rows | Edge rows |
| --- | ---: | ---: |
| September executable and original kit | 3,865 | 20,302 |
| Maintained parent and kit before the well-12 change | 3,864 | 20,300 |
| Same parent and corrected kit | 3,864 | 10,962 |
| KG producer candidate and corrected kit | 3,864 | 14,168 |
| Same candidate with explicit EC entries alone | 3,864 | 4,550 |

The kit-only change removes 9,338 edge rows. These comprise two assay-to-target links, 3,206 strain-to-GO rows, 2,924 strain-to-EC rows and 3,206 signed naphthol observations. The KG change then restores exactly the 3,206 signed observations. The remaining 10,962 edge rows and all 3,864 maintained node rows are identical as multisets across that second comparison. A release decision remains open for the strict range of the signed relation to a Procedure. [Modeling issue](https://github.com/CultureBotAI/EdgeMech/issues/564)

### Reproduction

Use the [native launcher](../../scripts/adhoc/replay_opposing_well_cohort_20261210.py) from this checkout. Supply the KG interpreter, the two maintained KG checkouts, the historical executable and the original data used in the [single-record replay](oenococcus-opposing-wells-native-20261210.md). The launcher authenticates the compressed #573 roster, the complete BacDive raw stream, the kit files and the GO/METPO inputs. For the historical arm it reconstructs the complete merged row in the authenticated September header order and compares its SHA-256 with the corresponding original occurrence. Each arm writes only the bounded producer outputs to a fresh private directory. Keep the existing release files in place.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
run() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_opposing_well_cohort_20261210.py compare \
    --kg-data "$KG_DATA" --queue "$QUEUE_573" --historical "$HISTORICAL" \
    --parent "$MAINTAINED" --fixed "$REPAIRED" --base-kit "$BASE_KIT" \
    --kit-23 "$KIT_23" --kit-25 "$KIT_25" "$@"
}
run --phase canary --out "$OUT/h12"
pin=e37c83e0cc107042dd48ffd76b4df0315ba79d16916231ab8d84e67f5c7e8771
printf '%s  %s\n' "$pin" "$OUT/h12/result.json" | shasum -a 256 -c -
run --phase full --accepted-canary "$OUT/h12/result.json" --canary-sha256 "$pin" --out "$OUT/cohort"
printf '%s  %s\n' 100b32d938454dce9b2d6f9ec106c847d9a8c1a4fc1f5869cc91be965f589b5d "$OUT/cohort/result.json" | shasum -a 256 -c -
```

The pinned one-record run took 61 seconds and the full five-arm comparison took 73 seconds on M1. Both used one native process at a time. The private H-12 witness in the full receipt equals the reopened pilot witness.
