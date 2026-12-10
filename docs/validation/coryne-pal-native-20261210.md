# API Coryne PAL in the BacDive producer

The corrected kit assigns PAL to alkaline phosphatase (EC:3.1.3.1 and GO:0004035). The original kit assigned EC:4.3.1.24 and GO:0004664. The ordinary BacDive transform ran both complete kit files through the same KG-Microbe executable at `61576d270cc100997dd9c8950f3aea3fdfd38f39`. The source cohort comprised 112 eligible September originals with a matching explicitly encoded enzyme entry attributed to API Coryne. The results describe candidate graph output and carry zero individual scientific or release credit. [Kit correction](https://github.com/CultureBotAI/assay-metadata/pull/28) · [Private source roster and public counts](https://github.com/CultureBotAI/EdgeMech/pull/584)

| Original raw container | Originals | Physical PAL entries | Signed PAL observations in each arm |
| --- | ---: | ---: | ---: |
| Single dictionary | 110 | 110 | 91 positive, 19 negative |
| List of dictionaries | 2 | 5 | 0 |
| Total | 112 | 115 | 110 |

For all 110 processed wells, the strain-to-GO row changed to the corrected activity with its original sign. The candidate removed 107 signed strain-to-EC:4.3.1.24 assertions. For the other three processed wells, the negative EC:4.3.1.24 assertion also appeared in the control containing only explicit enzyme-array entries. That control had eight negative EC:4.3.1.24 rows overall. Three matched negative PAL observations, four belonged to positive singleton PAL records, and one belonged to a skipped list. Across all 112 records this control also produced both signs of EC:3.1.3.1. Consequently no additional strain-to-EC:3.1.3.1 row was needed when the well’s molecular target changed. The enzyme-array output establishes a computational source. Every selected original has an enzyme entry explicitly attributed to automatic annotation.

The physical node comparison found one Procedure row with an updated label and description, and 770 unchanged node rows. The physical edge comparison found 6,509 unchanged rows, 219 removals and 112 additions. The differences comprise the 217 removed and 110 added strain-target rows described above plus two removed and two added generic assay-target links. The two list-valued records contain respectively two and three positive results. The producer skips each list before visiting its wells, leaving all five original source entries unrepresented by a signed PAL observation. Each physical entry and its parent-reference tokens remain in the private readback. [Skipped panel issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2159) · [Strict modeling of a signed relation to a Procedure](https://github.com/CultureBotAI/EdgeMech/issues/564)

## Reproduction

The [launcher](../../scripts/adhoc/replay_coryne_pal_20261210.py) authenticates the complete original BacDive input and both served kit files, then runs each private source projection through the [existing native fixture](https://github.com/CultureBotAI/EdgeMech/pull/577). Each projection includes the full original API coryne panel in its original container, explicit enzyme entries bearing either relevant EC identifier and their reference records. The base and candidate arms use identical original input records. A third arm removes only the PAL field from each physical panel. A fourth arm uses only the explicit enzyme array. The latter two controls use the corrected kit and the identical producer revision. Each output comparison retains physical row multiplicities.

Set the paths below to the authenticated inputs and a fresh private output directory. The producer requires the KG runtime and its versioned GO and METPO resources. The first run selects one real dictionary record, and the second rechecks that same original and its four rendered outcomes within the cohort. The full receipt retains the original ordinal, source locators and per-record results privately.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
run() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_coryne_pal_20261210.py compare \
    --kg-code "$KG_CHECKOUT" --kg-data "$KG_DATA" --roster "$ROSTER_584" \
    --base-kit "$KIT_19" --candidate-kit "$KIT_28" "$@"
}
run --phase canary --out "$OUT/pilot"
pin=1594a89bf21de3bb99039886814e70a6492886eaba1636ef26181543237dcc20
printf '%s  %s\n' "$pin" "$OUT/pilot/result.json" | shasum -a 256 -c -
run --phase full --accepted-canary "$OUT/pilot/result.json" --canary-sha256 "$pin" --out "$OUT/full"
printf '%s  %s\n' 05ae9961f5c13e4dff0d507d4a2f4be4886ca41da0f1aced823d299fa25f17f8 "$OUT/full/result.json" | shasum -a 256 -c -
```
