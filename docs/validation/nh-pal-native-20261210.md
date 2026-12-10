# API NH PAL in the BacDive graph producer

Changing the API NH well definition to alkaline phosphatase corrected 55 strain-level activity assignments in a replay of 58 original records. The earlier kit classified the well as phenylalanine deaminase. The manufacturer identifies well 9a as alkaline phosphatase on page 6 of the English REF 10400 insert, revision 07487P. The graph replay compares two candidate kit exports at the same KG-Microbe revision. A released full-graph rebuild is still pending. [Manufacturer’s insert](https://www.cantonhealth.org/pdf/400-001-06-13-A_API%20NH%20System%20BioMerieux%20Product%20Insert.pdf#page=6) · [Base export](https://github.com/CultureBotAI/assay-metadata/pull/28) · [Corrected export](https://github.com/CultureBotAI/assay-metadata/pull/30)

| Result in the selected records | Verified count |
| --- | ---: |
| Eligible originals with an automatic enzyme annotation attributed to API NH | 58 |
| Physical PAL fields in the original JSON | 61 |
| Single-object panels producing a signed well in both runs | 55 (3 positive, 52 negative) |
| List-valued panels skipped by both runs | 3 records containing 6 negative readings |
| Strain assertions removed for EC:4.3.1.24 and GO:0004664 | 55 per target |
| Strain assertions added for GO:0004035 | 55 |
| Records with both signs of EC:3.1.3.1 in the direct-enzyme control | 58 |

Across the four runs, the signed Procedure observation was preserved wherever the producer emitted it. The new kit changed the Procedure’s name and description and replaced both generic assay-to-target links. Comparing complete physical rows between the two kit exports gave 112 removed edges, 57 added edges and 2,769 identical edges. The node comparison found one replaced record and 716 identical records. The two control runs establish which strain results also arise from the explicit enzyme fields. They do not establish how many independent experiments took place. The list-container issue tracks the separate observations the producer skipped. These counts add zero individual scientific assessments. [List-valued panel issue](https://github.com/Knowledge-Graph-Hub/kg-microbe/issues/2159)

## Reproduction

Use the environment and authenticated raw input described in the CORYNE replay. Pass `--panel nh` to the same launcher and use the #28 and #30 complete kit exports. The source directory and case-level results stay private. [Shared launcher and prerequisites](coryne-pal-native-20261210.md)

```sh
run_nh() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_coryne_pal_20261210.py compare --panel nh \
    --kg-code "$KG_CHECKOUT" --kg-data "$KG_DATA" --roster "$ROSTER_584" \
    --base-kit "$KIT_28" --candidate-kit "$KIT_30" "$@"
}
run_nh --phase canary --out "$OUT/nh-pilot"
pin=c06df59ca7fbb4fdcefcdf22ffc9727626daf217367e9c0d4701700e3315d6bb
printf '%s  %s\n' "$pin" "$OUT/nh-pilot/result.json" | shasum -a 256 -c -
run_nh --phase full --accepted-canary "$OUT/nh-pilot/result.json" \
  --canary-sha256 "$pin" --out "$OUT/nh-full"
printf '%s  %s\n' 48d937d4901e06d67a0cb4bd53ff28830d1c2d9b4c983635bc9b284b539f3c9a "$OUT/nh-full/result.json" | shasum -a 256 -c -
```

The first exploratory input contained a list. It reproduced the missing strain-to-well observation and changed only the generic mappings. The qualifying run used the first dictionary panel by source index and reopened a negative signed well in the baseline and corrected tables. The existing CORYNE run reproduced its previously accepted complete pilot digest. The two kit cohorts can overlap.
