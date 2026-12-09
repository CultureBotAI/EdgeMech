# Downstream PAL assay identity check

Changing the PAL well in API rID32STR to alkaline phosphatase changes one KG-Microbe assay node and two assay target edges. The frozen September 29 release still contains the old identities. Its separate enzyme–chemical assertion at edge ordinal 7,504 remains withheld pending source adjudication. This replay adds zero scientific or production credit. [EdgeMech issue 416](https://github.com/CultureBotAI/EdgeMech/issues/416)

| September consumer output | Baseline | Candidate |
| --- | --- | --- |
| Node `kgmicrobe.assay:API_rID32STR_PAL` | API rID32STR - Phenylalanine deaminase | API rID32STR - Alkaline phosphatase |
| `MICRO:0001206` EC target | EC:4.3.1.24 | EC:3.1.3.1 |
| `MICRO:0001206` GO target and authoritative label | GO:0004664, prephenate dehydratase activity | GO:0004035, alkaline phosphatase activity |
| KO in the source JSON | K10775 | Empty |
| Emitted KO or chemical targets for this well | 0 | 0 |

The control matches the September release node at ordinal 22,386 and edge ordinals 2,907,413 and 2,907,414 on every producer column. Both assay edges identify `infores:assay-metadata` as their primary source. The separate `EC:3.1.3.1 biolink:has_input CHEBI:355715` edge identifies `infores:bacdive` and came from its legacy TSV. The candidate supplies no replacement chemical. [Historical producer](https://github.com/Knowledge-Graph-Hub/kg-microbe/blob/1408e7099d039026d7611c240938d8e177753406/kg_microbe/transform_utils/bacdive/bacdive.py)

Across the entire kit JSON, seven fields changed at `/api_kits/3/wells/5`. Every other source field compares equal. Of 503 generated assay nodes, 502 remain identical. Of 563 assay edges, 561 remain identical. All 156 shared target declarations remain identical. The counts compare every emitted column and retain duplicate rows. They cover only the assay metadata consumer. A corrected published graph still needs separate verification. [Baseline JSON](https://github.com/CultureBotAI/assay-metadata/blob/441eeb4d8c16f70300cbb382980852fb79306464/data/assay_kits_simple.json) · [Candidate JSON](https://github.com/CultureBotAI/assay-metadata/blob/780b2dd13db7adb763228295ada2c234dacc993c/data/assay_kits_simple.json)

## Reproduction

Use the historical KG Python environment, the KG code checkout at `1408e7099`, the retained KG data root including the September raw guards and merged members, and the two assay source revisions above. The helper verifies the baseline and candidate bytes, the guarded Python package and the GO database digest. It calls BacDive's own assay preparation method with the native headers. It reads and hashes the original merged TSVs without generating any graph files. [Helper](../../scripts/adhoc/replay_pal_assay_metadata_20261209.py)

```sh
replay() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_pal_assay_metadata_20261209.py \
    --kg-code "$KG_CODE" --kg-data "$KG_DATA" --assay-repo "$ASSAY_REPO" \
    --candidate-file "$CANDIDATE_JSON" --phase "$1" --output "$PRIVATE_OUT/$1.json"
}
replay canary
shasum -a 256 "$PRIVATE_OUT/canary.json"
```

Reopen the one-well result and compare its digest before running `replay full` in the same shell. Each invocation requires a fresh output path. The private result digests are `f0d5286489354a628e7b97a1fc73ca7db32cab5f5013b3f9364dbf66a4d5176f` for the canary and `217fc591b349159ee1e5e1e3fca4002556edf1cf4a87436582ac753fbdba77d7` for the full comparison.
