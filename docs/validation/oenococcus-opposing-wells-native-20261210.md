# BacDive 6810 and the two opposing alkaline phosphatase assertions

For *Oenococcus oeni* Baudry 1, the corrected kit metadata and the repaired BacDive producer remove the positive strain-to-EC:3.1.3.1 and strain-to-GO:0004035 assertions. They retain the negative alkaline well 2, positive acid well 11 and positive naphthol well 12. The negative EC:3.1.3.1 assertion also survives when the kit observation block is withheld entirely. No new enzyme identity is required for well 12. [Kit correction](https://github.com/CultureBotAI/assay-metadata/pull/25) · [KG producer candidate](https://github.com/Knowledge-Graph-Hub/kg-microbe/pull/2158)

The signed panel at raw record index 6776 points to CIP 106144 via reference 121401. Three separate entries in its enzyme array point to reference 68382, described as automatically annotated from API ZYM. They give negative EC:3.1.3.1, positive EC:3.1.3.2, and a positive naphthol entry without an EC. The two blocks describe the same source assay at different levels. The enzyme entries supply a separate computational route, without independent experimental corroboration. Neither reference has a DOI. The record's other nine DOI mentions retain their original roles. [BacDive record](https://bacdive.dsmz.de/strain/6810) · [Raw and release exposure](https://github.com/CultureBotAI/EdgeMech/pull/569)

| Native run on this one source record | Edges | What reached the output |
| --- | ---: | --- |
| September producer and original kit | 18 | Both signs for alkaline EC and GO. The two strain–EC rows reproduce September originals 7,029,793 and 7,029,794 on all seven producer identity and provenance columns. |
| Maintained parent and kit before the well-12 change | 18 | Both molecular signs and all three signed wells. The maintained relation column uses the signed METPO property. |
| Maintained parent and corrected kit | 13 | Five rows removed. Two linked well 12 to EC/GO, two propagated those positive links to the strain, and one carried the positive well observation. |
| KG producer candidate and corrected kit | 14 | All previous rows preserved and the positive well 12 restored. The negative alkaline EC/GO and positive acid EC/GO survive. |
| Same candidate and kit, enzyme-array-only strain input | 9 | Two strain observations, negative alkaline EC and positive acid EC. The seven generic assay rows come from kit metadata. |

Each graph has eight nodes. All four maintained runs have identical node contents across every column. The comparison checks every edge and node using sorted full physical rows, preserving duplicates. All three assay nodes are Procedures. The signed predicates' declared enzyme range still requires a release decision. One strain and three kit wells were exercised. The historical release, group counts, and scientific admissions are unchanged. [Modeling review](https://github.com/CultureBotAI/EdgeMech/issues/564)

## Reproduction

Use the [native replay](../../scripts/adhoc/replay_opposed_bacdive_wells_20261210.py) from this checkout with the same KG Python environment and original data root as [the preceding replay](valine-assay-and-well-consumer-20261210.md). Supply the complete served JSON at each cited revision. The helper authenticates the whole raw download, extracts only the three fields and three derived enzyme entries, and runs the ordinary BacDive producer with the corresponding kit definitions. It checks the complete generated TSVs and publishes a receipt in a fresh private directory.

```sh
set -eu
umask 077
mkdir -m 700 "$OUT"
run() {
  "$KG_PYTHON" -I -B scripts/adhoc/replay_opposed_bacdive_wells_20261210.py \
    --arm "$1" --kg-code "$2" --kg-data "$KG_DATA" --kit "$3" --out "$OUT/$1"
}
run september "$HISTORICAL" "$BASE_KIT"
printf '%s  %s\n' 772e275af748cb914eaca6dd766a9d7f2bceb8351ec28ecbb8377db4e8689c50 "$OUT/september/receipt.json" | shasum -a 256 -c -
run parent-old "$MAINTAINED" "$KIT_23"
run parent-new "$MAINTAINED" "$KIT_25"
run fixed-new "$REPAIRED" "$KIT_25"
run fixed-direct "$REPAIRED" "$KIT_25"
```

The original positive and negative release rows remain independent historical assertions. The retained September native receipt has SHA-256 `772e275af748cb914eaca6dd766a9d7f2bceb8351ec28ecbb8377db4e8689c50`. The corrected combined-input receipt is `d5163bee753b0bb4ee9714ae705ba15142c95da63ee9856e576788e8610219ee`. The enzyme-array-only receipt is `d1115ae80d58d23b2777b6c464f7a896ea0c90bb36c49d20584dba2532418a94`.
